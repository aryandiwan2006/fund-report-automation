"""Generate SYNTHETIC monthly NAV data for demos. Not real market data."""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
dates = pd.date_range("2023-01-31", periods=36, freq="ME")
specs = {  # fund: (mean monthly return, monthly volatility)
    "Benchmark Index": (0.008, 0.035),
    "Growth Fund": (0.011, 0.050),
    "Balanced Fund": (0.007, 0.025),
    "Debt Fund": (0.005, 0.008),
}
rows = []
for fund, (mu, sigma) in specs.items():
    nav = 100.0
    for d in dates:
        nav *= 1 + rng.normal(mu, sigma)
        rows.append({"date": d.date().isoformat(), "fund": fund, "nav": round(nav, 4)})
clean = pd.DataFrame(rows)
clean.to_csv("sample_data/sample_nav.csv", index=False)

# messy copy: duplicates, bad date, missing/negative NAV, extra spaces
messy = clean.copy()
messy.loc[5, "nav"] = None
messy.loc[12, "date"] = "not-a-date"
messy.loc[20, "nav"] = -5
messy = pd.concat([messy, messy.iloc[[30, 31]]], ignore_index=True)  # duplicates
messy.loc[40, "fund"] = " Growth Fund "
messy.to_csv("sample_data/sample_nav_messy.csv", index=False)
print("Wrote sample_data/sample_nav.csv and sample_nav_messy.csv")
