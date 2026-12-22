# Company valuation — design (v1.1)

**Status:** reviewed by the owner 2026-12-21, who added D30 and D31; listed companies being built first (§9).

## 1. What it answers

*What is this company worth today, on its current business alone?* No growth forecast, no price target.
It shows three things together, for the whole company and per share:

1. **Net assets**: what shareholders own on the balance sheet.
2. **Value of current profits** (earnings power value): the last 12 months' operating profit, taxed and
   continued forever with no growth.
3. **What it costs to buy**: market value and enterprise value at today's price, or at the offer price for an IPO.

The gap between 2 and 3 is the part of the price today's profits do not support. Nearly every healthy company
has one, because markets pay for growth. The output says so and never calls a stock cheap, expensive, buy or sell.

It must work for listed companies, for IPOs known only from a prospectus, and for any company whose figures someone
can supply.

## 2. Decisions

| # | Decision | Source |
|---|---|---|
| D23 | Value the current business only: no growth input, no DCF, no Graham formula. | owner |
| D24 | Show intrinsic value beside the cost to buy; no peer multiples. | owner |
| D25 | Look the company up at the SEC; if it is an IPO with a prospectus, or nothing is found, ask for an inputs file. | owner |
| D26 | Never read figures out of a prospectus automatically (§5). | proposed, reviewed |
| D27 | Profit is **operating income, last 12 months**, taxed at a flat **25 %**. | proposed, reviewed |
| D28 | Required return: **9 %** by default, with one point either side always shown; `--return` overrides. | proposed, reviewed |
| D29 | Banks, insurers and other lenders show net assets and market value only. | proposed, reviewed |
| D30 | Second opinion: the **average operating margin of up to four fiscal years × current sales**, not average past profit, which would mark down companies for having grown. | owner |
| D31 | **Losses are shown as negative values**, with a warning, not as `n/a`. | owner |

This supersedes the plan to add Graham's revised value in 1.1 (D7).

## 3. Definitions

| Figure | Definition |
|---|---|
| Net assets | common stockholders' equity, latest quarter |
| Tangible net assets | net assets − goodwill and other intangibles |
| Current profit | sum of the last four quarters' operating income; the latest fiscal year if four consecutive quarters are not available |
| Value of current profits | current profit × (1 − 25 %) ÷ required return − total debt + cash and short-term investments − minority interest − preferred stock |
| Value at the average margin | the same, using (mean operating margin of the last four fiscal years) × current sales as the profit; `null` with fewer than three years |
| Market value | price × diluted shares |
| Enterprise value | market value + total debt + minority interest + preferred stock − cash and short-term investments |
| Not explained by current profits | (price − value of current profits per share) ÷ price, counting a negative value as zero; against net assets when the company is losing money |

* Per-share figures divide by diluted shares from the latest quarter.
* **A loss gives a negative value**, with a `current_loss` or `average_loss` warning. It means "if these losses went on
  forever", which no company allows, so it signals the size of the problem rather than a price. Shareholders cannot lose
  more than they paid.
* **Why operating income, not Yahoo's "EBIT":** that line includes one-off and non-operating items. IBM's 2022 is
  $2.4B on it against $8.2B of operating income.
* **Why a flat tax rate:** reported rates swing with one-offs (Reddit 0.1 % one year, 26 % the next). 25 % approximates
  the 21 % US federal rate plus state tax.
* **Known limits:** lease liabilities count as debt although operating income is already net of operating-lease
  cost, which slightly understates companies with many leases. Lending arms (IBM Financing) make debt look heavier
  than it is. One year's profit can be unusually good or bad, which is what the average margin is for.

### Worked check (recorded data, 2026-11-11)

These become the expected values in the tests.

| Per share | Price | Net assets | Tangible | Current profits at 8 / 9 / 10 % | Average margin (9 %) | Not explained |
|---|---|---|---|---|---|---|
| IBM | $248.14 | $37.27 | -$55.56 | $66.41 / $52.42 / $41.23 | $37.00 (15.8 %) | 79 % |
| MSFT | $520.78 | $63.19 | $44.74 | $206.42 / $183.59 / $165.33 | $174.29 (44.7 %) | 65 % |
| RDDT | $105.56 | $17.74 | $17.48 | $57.04 / $52.36 / $48.61 | -$6.26 (-16.6 %) | 50 % |

## 4. Finding the data

1. **Yahoo has price, operating income and a balance sheet:** value it. Nothing else is asked.
2. **Otherwise, search the SEC** by ticker, then by company name.
   * **One match with a prospectus** (S-1, F-1, their amendments, or 424B): report it as an IPO, link the newest
     filing, and hand back a blank inputs file.
   * **Several matches:** list them with their SEC number (CIK) and let the user choose. Never guess.
   * **No match, or a match with no prospectus:** hand back a blank inputs file too, for private companies, foreign
     listings and anything else neither source covers. When nothing was found the message says so and asks to
     check the spelling first, so a typo is not mistaken for an unlisted company.
3. **An inputs file is supplied:** use it, and contact neither Yahoo nor the SEC.

**SEC access rules:** free, no key, at most 10 requests a second, and each request must identify the caller with a
contact email. That email is a new setting, `SEC_CONTACT`; without it the lookup is skipped with a message saying so.
SEC failures are upstream errors, like Yahoo's. Lookups are cached for the day.

## 5. Why the prospectus is not read automatically

The SEC exempts IPO registration statements from machine-readable tagging, so the figures exist only as tables in a
document, laid out differently by each company. A misread column or a missed "in thousands" gives a confident wrong
answer. A person or an AI agent fills in the file instead, with a page number for every figure, so partners can check
it. An automatic reader could later fill in the same file without changing anything else here.

## 6. The inputs file

The format is defined by a JSON Schema that ships with the package,
[`src/stockyard/schemas/valuation-inputs-1.schema.json`](../../src/stockyard/schemas/valuation-inputs-1.schema.json).
That file is the contract: the code validates against it, and a test checks the example below against it.
`stockyard schema valuation-inputs` prints it, so an agent can read the format without the repository.
A breaking change gets a new file, `valuation-inputs-2.schema.json`.

The blank version arrives with whatever is known filled in:
the company name, CIK and prospectus link for an IPO, or only the name as typed when nothing was found.

```json
{
  "schema": "stockyard.valuation-inputs/1",
  "company": "Acme Robotics (example)",
  "cik": "0000000000",
  "source_document": "https://www.sec.gov/...",
  "units": "millions",
  "balance_sheet_date": "2026-09-30",
  "financial_company": false,
  "operating_income_latest_year":   {"value": -40.0, "page": 14},
  "operating_income_current_interim": {"value": -15.0, "page": 14},
  "operating_income_prior_interim": {"value": -22.0, "page": 14},
  "cash_and_short_term_investments": {"value": 280.0, "page": 58},
  "total_debt":                     {"value": 20.0,  "page": 58},
  "stockholders_equity":            {"value": 310.0, "page": 58},
  "goodwill_and_intangibles":       {"value": 0.0,   "page": 58},
  "shares_after_offering":          {"value": 100.0, "page": 11},
  "options":                        {"value": 8.0, "average_strike": 3.00, "page": 12},
  "restricted_stock_units":         {"value": 2.0,   "page": 12},
  "offer_price":                    {"low": 14.00, "high": 16.00, "page": 1},
  "margin_history": {
    "sales_last_12_months": {"value": 180.0, "page": 14},
    "years": [
      {"fiscal_year": 2025, "sales": 150.0, "operating_income": -40.0, "page": 14},
      {"fiscal_year": 2024, "sales": 90.0,  "operating_income": -35.0, "page": 14}
    ]
  }
}
```

* **`source_document`** is required: a link, or the name of the report the page numbers refer to. **`cik`** may be `null`.
* **For an IPO, balance-sheet figures come from the "pro forma as adjusted" column** of the Capitalization table. It already
  includes the money raised and the conversion of preferred stock, so neither can be counted twice.
* **Last 12 months** = latest year + current interim − same interim a year earlier (here −40 − 15 + 22 = −33).
* **Shares** = after the offering + restricted units + options net of what their exercise would buy back at the offer
  price. The headline count in a prospectus usually leaves these out.
* **`margin_history` is optional**: up to four fiscal years. Prospectuses often show only two or three; with fewer than
  three, the average-margin value is `null`.
* **`offer_price` may be `null`** when there is no price, as for a private company. Net assets and the value of current
  profits are still shown; market value, enterprise value and the gap are `null`, and every option counts as a share.
* **Validation:** every other figure needs a value and a page. Unknown fields, missing fields, text where a number belongs,
  or a low price above the high price are rejected with the field's name. Files over 64 KB are refused.

Acme loses money, so its value of current profits is negative: about -$15M, or -$0.14 a share, at 9 %. At $14–$16 it
costs $1.52B–$1.74B, has net assets of $2.86 a share, and 80–82 % of the price is not covered by net assets.

## 7. Where it appears

| Front end | Use |
|---|---|
| CLI | `stockyard valuation IBM`, `stockyard valuation "Acme Robotics"`, `stockyard valuation --from acme.json`; `--return 10`, plus the existing `--json` and `--no-cache` |
| Warren | `!value IBM`; for an IPO, or when nothing is found, it replies with the blank file attached (and the prospectus link if there is one), and `!value` with the completed file attached gives the valuation |
| Full report | a `valuation` section at the end of `stockyard report` and `!sr`, for listed companies |
| JSON | a `valuation` section in `stockyard.report/1` (adding a section is non-breaking) |

**New exit code 5, `inputs_needed`:** the company cannot be valued without an inputs file. With `--json` the error
document also carries the blank file, the prospectus link if there is one, and `match`: `ipo` or `none`, so an agent can
continue by itself and tell a typo from an IPO. This amends ADR-0003.

`!valuation` is accepted as well as `!value`.

Every valuation prints its assumptions (required return, tax rate, dates, source) and, when an
inputs file was used, that the figures were entered by hand and from which document.

## 8. Structure

* `data/sec.py`: company search, filing list and industry code. `data/valuation_inputs.py`: loads the file, validates it
  against the schema, and checks what a schema cannot (low price ≤ high price, file size).
* `research/valuation.py`: one pure function over a small `ValuationInputs` record. Yahoo data and the inputs file both
  produce that record, so listed companies and IPOs share the same arithmetic.
* Renderers and front ends as for every other section. The core still never imports Discord or matplotlib.

## 9. Plan

Each phase is test-first and ends green.

1. **Arithmetic** for listed companies from Yahoo data; expected values from §3.
2. **Text, JSON, CLI and `!value`** for listed companies. Usable from here.
3. **Inputs file**: schema, checks, share count, `--from`, Discord attachment.
4. **SEC lookup**: search, IPO detection, blank file, exit code 5, `SEC_CONTACT` in the deployment.
5. **Docs**: README calculation notes, `docs/agents.md`, ADR-0003 amendment, CHANGELOG.

## 10. To confirm while building

* The SEC is not reachable from the development sandbox. Phase 4 needs real responses recorded on the owner's machine,
  as was done for Yahoo, for one IPO in registration, one recently listed company and one bank.
* That recording must confirm the SEC company record carries the industry code used to recognise banks and insurers
  (D29). If it does not, a missing current-assets line in the balance sheet is the fallback signal.
