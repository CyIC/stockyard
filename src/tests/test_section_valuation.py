# -*- coding: utf-8 -*-
"""Valuation of today's business (docs/design/valuation.md §3)."""
import dataclasses
import datetime

import pandas as pd
import pytest

from stockyard.data.fundamentals import aligned_annual_fundamentals
from stockyard.research.report import build_report
from stockyard.research.valuation import valuation
from tests.builders import stock_data
from tests.fixture_replay import load_stock_data

AS_OF = datetime.date(2026, 2, 15)
QUARTERS = ("2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31")
SHEET = {
    "cash": 50.0,
    "short_term_investments": 30.0,
    "total_debt": 100.0,
    "stockholders_equity": 400.0,
    "tangible_net_assets": 300.0,
    "minority_interest": 5.0,
    "preferred_stock": 15.0,
    "shares_outstanding": 9.0,
    "current_assets": 200.0,
}


def _income(rows):
    """Income statement from {period_end: (revenue, operating_income, diluted_shares)}."""
    frame = pd.DataFrame.from_dict(rows, orient="index", columns=["revenue", "operating_income", "diluted_shares"])
    frame.index = pd.to_datetime(frame.index)
    return frame.astype(float)


def _company(quarterly=None, annual=None, sheet=None, price=True):
    """Price 10, 10 diluted shares, four quarters earning 9 on sales of 100, margins of 10 / 20 / 30 %."""
    data = stock_data(
        prices=("2025-01-02", "2026-02-13") if price else None,
        balance_quarterly={"2025-12-31": {**SHEET, **(sheet or {})}},
    )
    quarterly = _income({q: (100.0, 9.0, 10.0) for q in QUARTERS}) if quarterly is None else quarterly
    annual = (
        {"2023-12-31": (100, 10, 10), "2024-12-31": (200, 40, 10), "2025-12-31": (400, 120, 10)}
        if annual is None
        else annual
    )
    return dataclasses.replace(
        data, income_quarterly=quarterly, income_annual=_income(annual) if annual else pd.DataFrame()
    )


def _value(data, as_of=AS_OF, **kwargs):
    return valuation(data, aligned_annual_fundamentals(data, as_of), as_of, **kwargs)


def _per_share(result, basis):
    return {row.required_return: row.per_share for row in result.estimates if row.basis == basis}


def _codes(result):
    return {warning.code for warning in result.warnings}


def test_net_assets_and_cost_to_buy():
    result = _value(_company())

    assert (result.net_assets, result.net_assets_per_share) == (400.0, 40.0)
    assert (result.tangible_net_assets, result.tangible_net_assets_per_share) == (300.0, 30.0)
    assert (result.present_price, result.diluted_shares, result.market_value) == (10.0, 10.0, 100.0)
    assert result.enterprise_value == 100 + 100 + 5 + 15 - 80
    assert result.balance_sheet_date == datetime.date(2025, 12, 31)


def test_current_profits_forever_with_no_growth():
    result = _value(_company())

    assert (result.current_profit, result.current_sales) == (36.0, 400.0)
    assert result.profit_period == "12 months to 2025-12-31"
    # 36 x 0.75 / 0.09 = 300, less 100 debt, 5 minority and 15 preferred, plus 80 cash = 260
    assert _per_share(result, "current_profit")[0.09] == pytest.approx(26.0)
    assert list(_per_share(result, "current_profit")) == [0.08, 0.09, 0.10]
    total = next(row.total for row in result.estimates if row.required_return == 0.09)
    assert total == pytest.approx(260.0)


def test_average_margin_applies_to_current_sales():
    result = _value(_company())

    assert result.average_margin == pytest.approx(0.20) and result.margin_years == 3
    assert _per_share(result, "average_margin")[0.09] == pytest.approx((80 * 0.75 / 0.09 - 40) / 10)


def test_only_the_last_four_years_count_towards_the_margin():
    annual = {f"{year}-12-31": (100, margin, 10) for year, margin in zip(range(2021, 2026), (90, 10, 20, 30, 40))}
    result = _value(_company(annual=annual))
    assert result.average_margin == pytest.approx(0.25) and result.margin_years == 4


def test_fewer_than_three_years_gives_no_average_margin():
    result = _value(_company(annual={"2024-12-31": (200, 40, 10), "2025-12-31": (400, 120, 10)}))
    assert result.average_margin is None and result.margin_years == 2
    assert _per_share(result, "average_margin") == {} and "figure_unavailable" in _codes(result)


def test_the_required_return_can_be_changed():
    result = _value(_company(), required_return=0.12)
    assert result.required_return == 0.12
    assert list(_per_share(result, "current_profit")) == [0.11, 0.12, 0.13]
    assert _per_share(result, "current_profit")[0.12] == pytest.approx((36 * 0.75 / 0.12 - 40) / 10)


def test_a_loss_is_shown_as_a_negative_value_with_a_warning():
    result = _value(_company(quarterly=_income({q: (100.0, -9.0, 10.0) for q in QUARTERS})))
    assert _per_share(result, "current_profit")[0.09] == pytest.approx(-34.0)
    assert "current_loss" in _codes(result)
    assert result.price_not_explained == pytest.approx((10 - 40) / 10)  # against net assets of 40 a share
    assert result.price_compared_with == "net_assets"


def test_an_average_loss_is_shown_and_flagged():
    annual = {"2023-12-31": (100, -50, 10), "2024-12-31": (100, -40, 10), "2025-12-31": (100, 30, 10)}
    result = _value(_company(annual=annual))
    assert _per_share(result, "average_margin")[0.09] == pytest.approx((-80 * 0.75 / 0.09 - 40) / 10)
    assert "average_loss" in _codes(result) and "current_loss" not in _codes(result)


def test_debt_larger_than_the_business_explains_none_of_the_price():
    result = _value(_company(sheet={"total_debt": 5000.0}))
    assert _per_share(result, "current_profit")[0.09] < 0
    assert result.price_not_explained == 1.0 and result.price_compared_with == "current_profit"


def test_a_missing_quarter_falls_back_to_the_latest_fiscal_year():
    quarterly = _income({q: (100.0, 9.0, 10.0) for q in ("2024-12-31", *QUARTERS[1:])})  # 2025-03-31 absent
    result = _value(_company(quarterly=quarterly))
    assert result.profit_period == "fiscal year 2025" and result.current_profit == 120.0


def test_a_lender_gets_net_assets_and_market_value_only():
    result = _value(_company(sheet={"current_assets": None}))
    assert result.estimates == () and result.enterprise_value is None and result.price_not_explained is None
    assert result.net_assets_per_share == 40.0 and result.market_value == 100.0
    (warning,) = result.warnings
    assert warning.code == "not_applicable" and "no current assets reported" in warning.message


def test_missing_debt_counts_as_zero_with_a_warning():
    result = _value(_company(sheet={"total_debt": None}))
    assert _per_share(result, "current_profit")[0.09] == pytest.approx(36.0)
    assert any(w.code == "assumed_zero" and w.figure == "total_debt" for w in result.warnings)


def test_without_a_price_the_business_is_still_valued():
    result = _value(_company(price=False))
    assert _per_share(result, "current_profit")[0.09] == pytest.approx(26.0)
    assert result.present_price is result.market_value is result.enterprise_value is result.price_not_explained is None


def test_without_a_balance_sheet_or_profit_nothing_is_invented():
    result = _value(stock_data(prices=("2025-01-02", "2026-02-13")))
    assert result.estimates == () and result.net_assets is None and result.market_value is None
    assert "figure_unavailable" in _codes(result)


def test_reports_after_as_of_are_ignored():
    result = _value(_company(), as_of=datetime.date(2025, 12, 1))
    assert result.balance_sheet_date is None and result.profit_period == "fiscal year 2024"


@pytest.mark.parametrize(
    ("ticker", "net_assets", "tangible", "profits", "average", "margin", "gap"),
    [
        ("IBM", 37.27, -55.56, (66.41, 52.42, 41.23), 37.00, 0.158, 0.79),
        ("MSFT", 63.19, 44.74, (206.42, 183.59, 165.33), 174.29, 0.447, 0.65),
        ("RDDT", 17.74, 17.48, (57.04, 52.36, 48.61), -6.26, -0.166, 0.50),
    ],
)
def test_the_worked_check_in_the_design(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    ticker, net_assets, tangible, profits, average, margin, gap
):
    data, as_of = load_stock_data(ticker)
    result = build_report(data, as_of, sections=["valuation"]).sections["valuation"]

    assert result.net_assets_per_share == pytest.approx(net_assets, abs=0.005)
    assert result.tangible_net_assets_per_share == pytest.approx(tangible, abs=0.005)
    assert tuple(_per_share(result, "current_profit").values()) == pytest.approx(profits, abs=0.005)
    assert _per_share(result, "average_margin")[0.09] == pytest.approx(average, abs=0.005)
    assert result.average_margin == pytest.approx(margin, abs=0.0005) and result.margin_years == 4
    assert result.price_not_explained == pytest.approx(gap, abs=0.005)
    assert result.profit_period == "12 months to 2026-09-30"
