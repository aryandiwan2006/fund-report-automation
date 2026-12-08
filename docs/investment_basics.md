# Investment consulting basics (study notes)

Short revision notes for talking about this project in an investment-consulting
context. They are general background, not advice. Check anything you plan to
quote against the company's own material. Marsh's job description says
"DB client segment"; this almost certainly means **defined benefit** pension
plans, but confirm that with the recruiter.

## Defined benefit (DB) vs defined contribution (DC)

| | DB plan | DC plan |
|---|---|---|
| What is promised | A retirement benefit set by a formula (e.g. salary and years of service) | Only the contributions; the pot depends on investment results |
| Who carries investment risk | The employer / plan sponsor | The member |
| Typical reporting question | Are assets enough to pay the promised benefits? | How is each member's pot performing? |

## Key ideas

- **Liabilities**: the present value of the benefits the plan has promised, found by
  discounting future payments. The discount rate assumption matters a lot.
- **Funding ratio (funding level)** = assets / liabilities. Below 100% is a deficit,
  above is a surplus.
- **Asset allocation**: the split across equities, bonds and other assets. Most of
  a portfolio's long-run result comes from this choice.
- **Liability-driven investing (LDI)**: choosing assets (often bonds) so their value
  moves like the liabilities, to reduce funding-level swings.
- **Investment consultants** advise trustees and sponsors on allocation, manager
  selection and performance monitoring, and produce regular performance reports.
  Automating those reports is the point of this project.

## Performance reporting vocabulary

- **NAV (net asset value)**: value per unit of a fund. This project's input.
- **Benchmark**: an index or mix of indices a fund is judged against. **Excess
  return** = fund return - benchmark return.
- **Time-weighted return (TWR)**: removes the effect of when money goes in or out;
  used to judge a manager. **Money-weighted return (MWR / IRR)**: includes the
  timing of cash flows; reflects the investor's own experience. Returns computed
  from NAVs, as here, behave like time-weighted returns.
- **Gross vs net of fees**: returns before or after management fees.
- **Annualised return, volatility, Sharpe ratio, max drawdown**: see the metrics
  table in the README.
- **Attribution**: explaining excess return as asset allocation vs stock/manager
  selection. Not implemented here; a natural extension.

## Interview questions to prepare

1. **Why Flask, and how is FastAPI different?** Flask is a small, mature, synchronous
   (WSGI) framework. FastAPI is built on ASGI, supports async, validates requests
   from Python type hints (Pydantic) and generates OpenAPI docs automatically.
   Both are fine for an API this size; FastAPI is attractive when you want
   built-in validation and docs.
2. **What does the ORM give you?** SQLAlchemy maps Python classes to tables
   (`Run` and `FundMetric` here), builds queries from Python, and keeps the
   schema in code. Relationship: one run has many fund metric rows (foreign key
   `run_id`).
3. **How did you test it?** Unit tests for cleaning and metric formulas (with hand-
   computed expected values), report files re-opened and inspected, API tests with
   Flask's test client, and the third-party API faked so tests never hit the network.
4. **How would you deploy it?** The `Dockerfile` runs it under gunicorn with a mounted
   volume for the SQLite file. In production you would use a managed database,
   secrets in environment variables, HTTPS and authentication.
5. **How do you handle a third-party API failing?** Timeout on every request,
   clear errors (400 for a bad scheme code, 502 when the upstream is down), and the
   rest of the app keeps working.
6. **What would you change next?** Authentication, background report jobs,
   rolling and calendar-year returns, performance attribution, a build step
   (Vite) for the front end.
7. **A bug the tests caught during development:** with three identical monthly returns,
   floating-point noise produced a volatility of about 1e-17 and a Sharpe ratio of
   2.6 quadrillion. A test caught it, and the fix was to treat volatility below a
   tiny threshold as zero.
