# -*- coding: utf-8 -*-
"""What today's business is worth, beside what it costs to buy (docs/design/valuation.md).

No growth is forecast. ``value_company`` works on ValuationInputs, so where the figures came from does not
matter; ``valuation`` is the report section that builds them from StockData.
"""
import datetime
from dataclasses import dataclass
from statistics import mean

from stockyard.data.fundamentals import AlignedFundamentals
from stockyard.data.snapshot import StockData
from stockyard.report_warning import ReportWarning
from stockyard.research import price_stats
from stockyard.research.models import ValuationEstimate, ValuationResult
from stockyard.research.sections import _reported

SECTION = "valuation"
TAX_RATE = 0.25  # D27: 21 % US federal plus state tax; reported rates swing with one-offs
REQUIRED_RETURN = 0.09  # D28
RETURN_STEP = 0.01
MARGIN_YEARS = 4  # D30: as many fiscal years as Yahoo supplies
MIN_MARGIN_YEARS = 3
FOUR_QUARTERS_DAYS = (250, 300)  # first to last period-end of four consecutive quarters


@dataclass(frozen=True)
class ValuationInputs:  # pylint: disable=too-many-instance-attributes
    """Everything a valuation needs. Money and shares in ones; None where unknown."""

    price: float | None
    diluted_shares: float | None
    balance_sheet_date: datetime.date | None
    net_assets: float | None
    tangible_net_assets: float | None
    total_debt: float
    cash: float
    minority_interest: float
    preferred_stock: float
    lender: bool
    profit_period: str | None
    sales: float | None
    operating_income: float | None
    margins: tuple  # operating margin per fiscal year, oldest first


def _warning(code: str, message: str, figure: str | None = None, **counts) -> ReportWarning:
    return ReportWarning(code, message, section=SECTION, figure=figure, **counts)


def _estimates(basis: str, profit: float, inputs: ValuationInputs, required_return: float) -> list[ValuationEstimate]:
    """After-tax profit continued forever at three required returns, less what comes before common shareholders."""
    prior_claims = inputs.total_debt + inputs.minority_interest + inputs.preferred_stock - inputs.cash
    estimates = []
    for step in (-1, 0, 1):
        rate = round(required_return + step * RETURN_STEP, 6)
        total = profit * (1 - TAX_RATE) / rate - prior_claims
        estimates.append(ValuationEstimate(basis, rate, total, _per_share(total, inputs)))
    return estimates


def _per_share(total: float | None, inputs: ValuationInputs) -> float | None:
    return total / inputs.diluted_shares if total is not None and inputs.diluted_shares else None


def _profit_estimates(inputs: ValuationInputs, average_margin: float | None, required_return: float) -> tuple:
    """(estimates, warnings) for current profit and for the average margin on current sales."""
    estimates, warnings = [], []
    if inputs.lender:
        message = "no current assets reported, as with banks, insurers and property companies: only net assets shown"
        return (), [_warning("not_applicable", message, "estimates")]
    if inputs.net_assets is None or inputs.operating_income is None:
        message = "current profits need a balance sheet and operating income"
        return (), [_warning("figure_unavailable", message, "estimates")]
    estimates += _estimates("current_profit", inputs.operating_income, inputs, required_return)
    if inputs.operating_income <= 0:
        message = "the company is losing money: this is the value if the losses never stopped, not a price"
        warnings.append(_warning("current_loss", message, "current_profit"))
    if average_margin is None:
        message = f"average_margin needs {MIN_MARGIN_YEARS} fiscal years; {len(inputs.margins)} available"
        counts = {"needed": MIN_MARGIN_YEARS, "available": len(inputs.margins)}
        warnings.append(_warning("figure_unavailable", message, "average_margin", **counts))
    elif inputs.sales is not None:
        estimates += _estimates("average_margin", average_margin * inputs.sales, inputs, required_return)
        if average_margin <= 0:
            message = (
                f"lost money on average over {len(inputs.margins)} fiscal years: past margins do not support a value"
            )
            warnings.append(_warning("average_loss", message, "average_margin"))
    return tuple(estimates), warnings


def _not_explained(inputs: ValuationInputs, estimates: tuple, required_return: float) -> tuple:
    """(share of the price above today's worth, what it was compared with)."""
    if not estimates or not inputs.price:
        return None, None
    basis = "current_profit" if inputs.operating_income > 0 else "net_assets"
    if basis == "net_assets":
        worth = _per_share(inputs.net_assets, inputs)
    else:
        worth = next(row.per_share for row in estimates if row.required_return == round(required_return, 6))
    if worth is None:
        return None, None
    return (inputs.price - max(worth, 0.0)) / inputs.price, basis


def value_company(inputs: ValuationInputs, required_return: float = REQUIRED_RETURN) -> ValuationResult:
    """Net assets and the value of current profits, beside market and enterprise value."""
    average_margin = mean(inputs.margins) if len(inputs.margins) >= MIN_MARGIN_YEARS else None
    estimates, warnings = _profit_estimates(inputs, average_margin, required_return)
    market_value = inputs.price * inputs.diluted_shares if inputs.price and inputs.diluted_shares else None
    enterprise_value = None
    if market_value is not None and inputs.net_assets is not None and not inputs.lender:
        claims = inputs.total_debt + inputs.minority_interest + inputs.preferred_stock
        enterprise_value = market_value + claims - inputs.cash
    not_explained, compared_with = _not_explained(inputs, estimates, required_return)
    return ValuationResult(
        present_price=inputs.price,
        diluted_shares=inputs.diluted_shares,
        balance_sheet_date=inputs.balance_sheet_date,
        profit_period=inputs.profit_period,
        required_return=required_return,
        tax_rate=TAX_RATE,
        net_assets=inputs.net_assets,
        net_assets_per_share=_per_share(inputs.net_assets, inputs),
        tangible_net_assets=inputs.tangible_net_assets,
        tangible_net_assets_per_share=_per_share(inputs.tangible_net_assets, inputs),
        current_sales=inputs.sales,
        current_profit=inputs.operating_income,
        average_margin=average_margin,
        margin_years=len(inputs.margins),
        estimates=estimates,
        market_value=market_value,
        enterprise_value=enterprise_value,
        price_not_explained=not_explained,
        price_compared_with=compared_with,
        warnings=tuple(warnings),
    )


def _figure(row, column: str) -> float | None:
    """One statement value; None if the column is absent or empty."""
    value = None if row is None else row.get(column)
    return None if value is None or value != value else float(value)  # pylint: disable=comparison-with-itself  # NaN


def _current_period(annual, quarterly) -> tuple:
    """(label, sales, operating income): the last four quarters, or the latest fiscal year if they have a gap."""
    recent = quarterly.iloc[-4:]
    if len(recent) == 4:
        span = (recent.index[-1] - recent.index[0]).days
        if FOUR_QUARTERS_DAYS[0] <= span <= FOUR_QUARTERS_DAYS[1] and recent["operating_income"].notna().all():
            sales = float(recent["revenue"].sum()) if recent["revenue"].notna().all() else None
            return f"12 months to {recent.index[-1].date()}", sales, float(recent["operating_income"].sum())
    if annual.empty:
        return None, None, None
    latest = annual.iloc[-1]
    return f"fiscal year {annual.index[-1].year}", _figure(latest, "revenue"), _figure(latest, "operating_income")


def _statements(frame, as_of: datetime.date):
    """Reported rows, with the columns valuation reads guaranteed to exist."""
    return _reported(frame, as_of).reindex(columns=["revenue", "operating_income", "diluted_shares"])


def valuation(
    data: StockData,
    fundamentals: AlignedFundamentals,
    as_of: datetime.date,
    required_return: float = REQUIRED_RETURN,
) -> ValuationResult:
    """The report section: today's business valued from the latest statements on or before ``as_of``."""
    del fundamentals
    annual, quarterly = _statements(data.income_annual, as_of), _statements(data.income_quarterly, as_of)
    sheets = _reported(data.balance_quarterly, as_of)
    if sheets.empty:
        sheets = _reported(data.balance_annual, as_of)
    sheet = None if sheets.empty else sheets.iloc[-1]
    period, sales, profit = _current_period(annual, quarterly)
    years = annual.iloc[-MARGIN_YEARS:]
    years = years[(years["revenue"] > 0) & years["operating_income"].notna()]
    shares = [_figure(frame.iloc[-1], "diluted_shares") for frame in (quarterly, annual) if not frame.empty]
    shares.append(_figure(sheet, "shares_outstanding"))
    debt, cash = _figure(sheet, "total_debt"), _figure(sheet, "cash")
    result = value_company(
        ValuationInputs(
            price=price_stats.present_price(data, as_of),
            diluted_shares=next((count for count in shares if count), None),
            balance_sheet_date=None if sheet is None else sheets.index[-1].date(),
            net_assets=_figure(sheet, "stockholders_equity"),
            tangible_net_assets=_figure(sheet, "tangible_net_assets"),
            total_debt=debt or 0.0,
            cash=(cash or 0.0) + (_figure(sheet, "short_term_investments") or 0.0),
            minority_interest=_figure(sheet, "minority_interest") or 0.0,
            preferred_stock=_figure(sheet, "preferred_stock") or 0.0,
            lender=sheet is not None and _figure(sheet, "current_assets") is None,
            profit_period=period,
            sales=sales,
            operating_income=profit,
            margins=tuple(years["operating_income"] / years["revenue"]),
        ),
        required_return,
    )
    if not result.estimates:
        return result
    assumed = [
        _warning("assumed_zero", f"{name} not reported; counted as zero", name)
        for name, value in (("total_debt", debt), ("cash", cash))
        if value is None
    ]
    return ValuationResult(**{**vars(result), "warnings": (*result.warnings, *assumed)})
