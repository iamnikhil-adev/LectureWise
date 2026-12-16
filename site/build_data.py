"""Export the per-minute fact table as site/minutes.js for the project page's lecture strip."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
CODE = {"slide_sec": "s", "code_sec": "c", "speaker_sec": "p", "other_sec": "o"}

fact = pd.read_csv(P / "fact_minute.csv")
topics = pd.read_csv(P / "dim_topic.csv").set_index("topic_key")["topic"]
lectures = pd.read_csv(P / "dim_lecture.csv")

fact["screen"] = fact[list(CODE)].idxmax(axis=1).map(CODE)  # what the camera showed most in that minute
rows = [
    [int(r.lecture_no), int(r.minute_index), r.screen, round(float(r.speaking_rate_wpm or 0)), int(r.topic_key)]
    for r in fact.itertuples()
]
assert len(rows) == len(fact) and {r[2] for r in rows} <= set("scpo")

out = {
    "rows": rows,  # lecture, minute, screen (s slide, c code, p speaker, o other), wpm, topic_key
    "topics": {int(k): v for k, v in topics.items()},
    "lectures": lectures[["lecture_no", "title", "youtube_url"]].to_dict("records"),
}
(ROOT / "site" / "minutes.js").write_text("window.MINUTES = " + json.dumps(out, separators=(",", ":")) + ";\n", encoding="utf-8")
print(len(rows), "minutes written;", fact["screen"].value_counts().to_dict())
