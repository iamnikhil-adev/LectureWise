"""Stage 7: assign topics and build the star schema that Power BI loads.

Topic per minute = topic whose keywords appear most in that minute's speech plus the slide text on
screen (slide words count double). Minutes with no keyword hit keep the previous minute's topic.

Writes to data/processed/:
  dim_lecture   lecture_no, title, duration_min, youtube_url, slides, segments, words_spoken
  dim_topic     topic_key, topic, topic_order
  dim_minute    minute_index, minute_label, block_5min
  fact_minute   lecture_no, minute_index, topic_key, topic_method, words_spoken, speech_sec, speaking_rate_wpm,
                slide_sec, code_sec, speaker_sec, other_sec, slide_changes, slide_words_on_screen,
                lecture_progress_pct, lecture_part
  slides        slide_id, lecture_no, topic_key, minute_index, first_sec, last_sec, on_screen_sec, start_label,
                title, text, words, mean_ocr_score, video_link
  segments      lecture_no, seg_id, minute_index, topic_key, start_sec, end_sec, start_label, text, words, video_link
Run after clean.py: .venv\\Scripts\\python.exe src\\build_model.py
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INTERIM, OUT = ROOT / "data" / "interim", ROOT / "data" / "processed"

TOPICS = {  # topic: keywords (matched whole-word, case-insensitive)
    # Only specific phrases: single words like "feature" or "label" occur in every ML lecture.
    "ML fundamentals": ["machine learning", "supervised", "unsupervised", "training data", "test data",
                        "feature vector", "feature vectors", "feature engineering", "labeled data", "unlabeled",
                        "paradigm", "generalize", "overfit", "overfitting"],
    "Distance & scaling": ["distance", "distances", "euclidean", "manhattan", "minkowski", "distance matrix",
                           "dissimilarity", "similarity", "scaling", "z-scaling", "normalize", "normalized"],
    "Clustering": ["cluster", "clusters", "clustering", "k-means", "centroid", "centroids", "hierarchical",
                   "linkage", "dendrogram", "exemplar"],
    "k-nearest neighbours": ["k-nearest", "knn", "nearest neighbor", "nearest neighbors", "neighbor", "neighbors"],
    "Logistic regression": ["logistic", "regression", "logisticregression", "sklearn", "scikit-learn", "weights",
                            "coefficient", "coefficients", "cutoff", "correlated features", "predict_proba"],
    "Model evaluation": ["accuracy", "sensitivity", "specificity", "positive predictive", "confusion matrix",
                         "false positive", "false positives", "false negative", "false negatives", "true positive",
                         "true positives", "roc", "auroc", "leave-one-out", "subsampling", "cross validation",
                         "training error", "test set", "testing methodology"],
    "Statistical sins": ["lie", "lies", "lying", "anscombe", "garbage in", "pictures", "sampling",
                         "non-representative", "cherry", "sharpshooter", "texas", "cancer", "survivor bias",
                         "misleading", "calhoun", "global warming", "fluctuations", "bad luck", "hypothesis",
                         "statistics", "statistical"],
    "Course wrap-up": ["announcements", "exam", "quiz", "problem set", "wrap up", "wrapup", "major topics",
                       "what's next", "optimization problems", "stochastic thinking", "modeling the world", "6.0002"],
}
UNASSIGNED = "Unassigned"
PATTERNS = {t: re.compile(r"\b(?:" + "|".join(re.escape(k) for k in sorted(kw, key=len, reverse=True)) + r")\b", re.I)
            for t, kw in TOPICS.items()}


def topic_scores(text: str) -> dict:
    return {t: len(p.findall(text)) for t, p in PATTERNS.items()}


def best_topic(scores: dict) -> str | None:
    top = max(scores.values())
    return None if top == 0 else next(t for t, s in scores.items() if s == top)


def mmss(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60:02d}:{sec % 60:02d}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sources = pd.read_csv(ROOT / "data/sources.csv")
    yt = sources.set_index("lecture_no")["youtube_id"]
    link = lambda lec, sec: f"https://www.youtube.com/watch?v={yt[lec]}&t={int(sec)}s"  # noqa: E731

    seg = pd.read_csv(INTERIM / "transcript_clean.csv")
    slides = pd.read_csv(INTERIM / "slides_clean.csv").fillna({"title": "", "text": ""})
    slide_frames = pd.read_csv(INTERIM / "slide_frames.csv")
    frames = pd.read_csv(INTERIM / "frame_classes.csv")

    topic_names = list(TOPICS) + [UNASSIGNED]
    topic_key = {t: i + 1 for i, t in enumerate(topic_names)}

    # ---- per-minute fact ----
    seg["minute_index"] = (seg["start_sec"] // 60).astype(int)
    frames["minute_index"] = frames["t_sec"] // 60
    slide_frames["minute_index"] = slide_frames["t_sec"] // 60
    slide_frames = slide_frames.merge(slides[["slide_id", "text", "words"]], on="slide_id", how="left")
    slides["minute_index"] = (slides["first_sec"] // 60).astype(int)

    facts = []
    for lec in sources.itertuples():
        duration = frames.loc[frames["lecture_no"] == lec.lecture_no, "t_sec"].max() + 5
        s_lec, f_lec = seg[seg["lecture_no"] == lec.lecture_no], frames[frames["lecture_no"] == lec.lecture_no]
        sf_lec = slide_frames[slide_frames["lecture_no"] == lec.lecture_no]
        prev = None
        for m in range(int(np.ceil(duration / 60))):
            lo, hi = m * 60, (m + 1) * 60
            in_min = s_lec[s_lec["minute_index"] == m]
            speech_sec = (s_lec["end_sec"].clip(upper=hi) - s_lec["start_sec"].clip(lower=lo)).clip(lower=0).sum()
            on_screen = sf_lec[sf_lec["minute_index"] == m]
            slide_text = " " + " ".join(on_screen.drop_duplicates("slide_id")["text"])
            text = " ".join(in_min["text"]) + slide_text * 2  # slide words count double
            topic = best_topic(topic_scores(text))
            method = "keywords" if topic else ("carried forward" if prev else "none")
            topic = topic or prev or UNASSIGNED
            prev = topic if topic != UNASSIGNED else prev
            counts = f_lec[f_lec["minute_index"] == m]["pred_label"].value_counts()
            words = int(in_min["words"].sum())
            facts.append({
                "lecture_no": lec.lecture_no, "minute_index": m, "topic_key": topic_key[topic], "topic_method": method,
                "words_spoken": words, "speech_sec": round(float(speech_sec), 1),
                "speaking_rate_wpm": round(words / (speech_sec / 60), 1) if speech_sec >= 15 else None,
                **{f"{c}_sec": int(counts.get(c, 0) * 5) for c in ["slide", "code", "speaker", "other"]},
                "slide_changes": int(((slides["lecture_no"] == lec.lecture_no) & (slides["minute_index"] == m)).sum()),
                "slide_words_on_screen": int(on_screen["words"].max()) if len(on_screen) else 0,
                "lecture_progress_pct": round(100 * (lo + 30) / duration, 1),
            })
    fact = pd.DataFrame(facts)
    fact["lecture_part"] = pd.cut(fact["lecture_progress_pct"], [0, 100 / 3, 200 / 3, 101],
                                  labels=["1 Start", "2 Middle", "3 End"]).astype(str)

    # ---- topics for detail tables ----
    minute_topic = fact.set_index(["lecture_no", "minute_index"])["topic_key"]
    slides["topic_key"] = [topic_key[best_topic(topic_scores(f"{r.title} {r.text}"))] if best_topic(topic_scores(f"{r.title} {r.text}"))
                           else minute_topic.get((r.lecture_no, r.minute_index), topic_key[UNASSIGNED])
                           for r in slides.itertuples()]
    seg["topic_key"] = [minute_topic[(r.lecture_no, r.minute_index)] for r in seg.itertuples()]

    # ---- write tables ----
    dim_lecture = sources[["lecture_no", "title", "duration_min", "youtube_id"]].copy()
    dim_lecture["youtube_url"] = "https://www.youtube.com/watch?v=" + dim_lecture.pop("youtube_id")
    dim_lecture["slides"] = dim_lecture["lecture_no"].map(slides["lecture_no"].value_counts()).fillna(0).astype(int)
    dim_lecture["segments"] = dim_lecture["lecture_no"].map(seg["lecture_no"].value_counts()).astype(int)
    dim_lecture["words_spoken"] = dim_lecture["lecture_no"].map(seg.groupby("lecture_no")["words"].sum()).astype(int)
    dim_lecture["lecture_label"] = "L" + dim_lecture["lecture_no"].astype(str) + " " + dim_lecture["title"]

    dim_topic = pd.DataFrame({"topic_key": list(topic_key.values()), "topic": topic_names,
                              "topic_order": list(topic_key.values())})
    dim_minute = pd.DataFrame({"minute_index": range(int(fact["minute_index"].max()) + 1)})
    dim_minute["minute_label"] = dim_minute["minute_index"].map(lambda m: f"{m:02d}")
    dim_minute["block_5min"] = dim_minute["minute_index"].map(lambda m: f"{m // 5 * 5:02d}-{m // 5 * 5 + 4:02d}")

    slides_out = slides.assign(start_label=slides["first_sec"].map(mmss),
                               video_link=[link(r.lecture_no, r.first_sec) for r in slides.itertuples()],
                               text=slides["text"].str.slice(0, 2000)).rename(columns={"mean_score": "mean_ocr_score"})
    slides_out = slides_out[["slide_id", "lecture_no", "topic_key", "minute_index", "first_sec", "last_sec",
                             "on_screen_sec", "start_label", "title", "text", "words", "mean_ocr_score", "video_link"]]
    seg_out = seg.assign(start_label=seg["start_sec"].map(mmss),
                         video_link=[link(r.lecture_no, r.start_sec) for r in seg.itertuples()])
    seg_out = seg_out[["lecture_no", "seg_id", "minute_index", "topic_key", "start_sec", "end_sec", "start_label",
                       "text", "words", "video_link"]]

    tables = {"dim_lecture": dim_lecture, "dim_topic": dim_topic, "dim_minute": dim_minute, "fact_minute": fact,
              "slides": slides_out, "segments": seg_out}
    for name, df in tables.items():
        df.to_csv(OUT / f"{name}.csv", index=False)

    # Referential checks: every fact/detail key must exist in its dimension.
    for name, df in [("fact_minute", fact), ("slides", slides_out), ("segments", seg_out)]:
        assert df["lecture_no"].isin(dim_lecture["lecture_no"]).all(), f"{name}: unknown lecture_no"
        assert df["topic_key"].isin(dim_topic["topic_key"]).all(), f"{name}: unknown topic_key"
        assert df["minute_index"].isin(dim_minute["minute_index"]).all(), f"{name}: unknown minute_index"
    assert not fact.duplicated(["lecture_no", "minute_index"]).any(), "fact_minute grain is not unique"

    for name, df in tables.items():
        print(f"{name}: {len(df)} rows")
    share = fact.merge(dim_topic, on="topic_key").groupby("topic").size().sort_values(ascending=False)
    print("\nminutes per topic:\n" + share.to_string())
    print("\ntopic_method:\n" + fact["topic_method"].value_counts().to_string())


if __name__ == "__main__":
    main()
