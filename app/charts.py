"""Chart generation (returns PNG bytes so it can go into Word / PowerPoint)."""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402


def growth_chart(clean: pd.DataFrame) -> bytes:
    """Line chart of each fund's NAV rebased to 100 at its first date."""
    fig, ax = plt.subplots(figsize=(8, 4))
    for fund, grp in clean.groupby("fund"):
        grp = grp.sort_values("date")
        ax.plot(grp["date"], grp["nav"] / grp["nav"].iloc[0] * 100, label=fund)
    ax.set_title("Growth of 100")
    ax.set_ylabel("Rebased NAV")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    return buf.getvalue()
