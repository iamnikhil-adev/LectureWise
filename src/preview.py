"""Static preview of the two main dashboard visuals, for the README (Power BI not required).
Reads data/processed/{fact_minute,dim_topic,dim_lecture}.csv, writes reports/dashboard_preview.png.
Run after build_model.py: .venv\\Scripts\\python.exe src\\preview.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
fact = pd.read_csv(P / "fact_minute.csv")
topics = pd.read_csv(P / "dim_topic.csv").sort_values("topic_order")
lectures = pd.read_csv(P / "dim_lecture.csv")

colors = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f", "#bab0ac"]
grid = fact.pivot(index="lecture_no", columns="minute_index", values="topic_key")
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 7.5), gridspec_kw={"height_ratios": [1, 1.1]})

ax1.imshow(np.ma.masked_invalid(grid.values - 1), aspect="auto", interpolation="nearest",
           cmap=ListedColormap(colors[:len(topics)]), vmin=0, vmax=len(topics) - 1)
ax1.set_yticks(range(len(grid)), [f"L{n} {t}" for n, t in lectures.set_index("lecture_no").loc[grid.index, "title"].items()])
ax1.set_xlabel("minute of lecture")
ax1.set_title("What each lecture minute was about (topic from speech + slide text)", loc="left")
ax1.legend(handles=[Patch(color=c, label=t) for c, t in zip(colors, topics["topic"])],
           ncol=5, fontsize=8, loc="upper left", bbox_to_anchor=(0, -0.18), frameon=False)

for n, g in fact.groupby("lecture_no"):
    ax2.plot(g["minute_index"], g["speaking_rate_wpm"].rolling(3, min_periods=1, center=True).mean(), label=f"L{n}")
ax2.set_xlabel("minute of lecture")
ax2.set_ylabel("words per minute (3-min rolling)")
ax2.set_title("Speaking pace", loc="left")
ax2.legend(ncol=5, fontsize=8, frameon=False)
ax2.grid(alpha=0.3)

fig.tight_layout()
out = ROOT / "reports" / "dashboard_preview.png"
fig.savefig(out, dpi=130)
print("wrote", out)
