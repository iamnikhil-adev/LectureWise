"""Stage 5: clean the raw transcript and OCR output, logging every step.

Reads  data/interim/asr/lecNN.csv, data/interim/ocr_raw.csv, data/interim/slide_frames.csv
Writes data/interim/transcript_clean.csv  (lecture_no, seg_id, start_sec, end_sec, text, words)
       data/interim/ocr_lines_clean.csv   (lecture_no, group_id, t_sec, line_no, text, score)
       data/interim/slides_clean.csv      (slide_id, lecture_no, first_sec, last_sec, on_screen_sec, n_groups,
                                           title, text, words, mean_score)
       data/interim/slide_frames.csv      (adds slide_id)
       reports/cleaning_log.csv           (table, step, rows_before, rows_after, rows_changed, note)
       reports/data_quality.csv           (table, check, raw_count, raw_pct, clean_count, clean_pct)
Run after transcribe.py and ocr_slides.py: .venv\\Scripts\\python.exe src\\clean.py
"""
import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"

# MIT's spoken licence notice at the start and end of every recording.
BOILERPLATE = re.compile(r"creative commons|commons licen[cs]e|opencourseware|ocw\.mit\.edu|make a donation|hundreds of mit courses"
                         r"|support will help|following content is", re.I)
FILLERS = re.compile(r"\b(?:um+|uh+|erm+|hmm+)\b[,.]?\s*", re.I)
# Variant spellings Whisper produced -> one canonical form. Names were checked against the human transcript.
TERMS = [
    (re.compile(r"\bk[ -]?means\b", re.I), "k-means"),
    (re.compile(r"\bk[ -]?nearest\b", re.I), "k-nearest"),
    (re.compile(r"\bk ?nn\b", re.I), "KNN"),
    (re.compile(r"\ba ?u ?roc\b", re.I), "AUROC"),
    (re.compile(r"\broc\b", re.I), "ROC"),
    (re.compile(r"\bpy ?lab\b", re.I), "PyLab"),
    (re.compile(r"\b(?:Gutek|Gutteig|Goodtag|Gutag)\b"), "Guttag"),
]
OCR_MIN_SCORE = 0.75
OCR_FOOTER = re.compile(r"^\s*(?:\d{1,3}|6\.?\s?0002.*|lecture\s*\d+\s*)$", re.I)

log_rows: list[dict] = []


def log(table: str, step: str, before: int, after: int, changed: int = 0, note: str = "") -> None:
    log_rows.append({"table": table, "step": step, "rows_before": before, "rows_after": after,
                     "rows_changed": changed, "note": note})


# ---------- transcript ----------

def transcript_issues(df: pd.DataFrame) -> dict:
    """Row-level problem flags, computed the same way on raw and clean data."""
    text = df["text"].fillna("").astype(str)
    same_lecture = df["lecture_no"] == df["lecture_no"].shift()
    inconsistent = pd.Series(False, index=df.index)
    for pattern, canonical in TERMS:
        inconsistent |= text.str.contains(pattern) & ~text.str.contains(re.escape(canonical))
    return {
        "empty_text": text.str.strip() == "",
        "licence_boilerplate": text.str.contains(BOILERPLATE),
        "duplicate_consecutive": same_lecture & (text.str.lower() == text.shift().str.lower()),
        "overlapping_timestamps": same_lecture & (df["start_sec"] < df["end_sec"].shift()),
        "non_positive_duration": df["end_sec"] <= df["start_sec"],
        "filler_words": text.str.contains(FILLERS),
        "inconsistent_terms": inconsistent,
    }


def strip_boilerplate(df: pd.DataFrame) -> pd.DataFrame:
    """Drop the licence notice: everything up to the last match in the first 60 s, and from the first match in the last 60 s."""
    keep = []
    for _, g in df.groupby("lecture_no", sort=False):
        hits = g["text"].str.contains(BOILERPLATE)
        start_hits = g.index[hits & (g["start_sec"] < 60)]
        end_hits = g.index[hits & (g["start_sec"] > g["end_sec"].max() - 60)]
        lo = g.index.get_loc(start_hits[-1]) + 1 if len(start_hits) else 0
        hi = g.index.get_loc(end_hits[0]) if len(end_hits) else len(g)
        keep.append(g.iloc[lo:hi])
    return pd.concat(keep)


def clean_transcript() -> pd.DataFrame:
    raw = pd.concat(pd.read_csv(f) for f in sorted((INTERIM / "asr").glob("lec*.csv")))
    raw = raw.sort_values(["lecture_no", "start_sec"]).reset_index(drop=True)
    df = raw.copy()
    df["text"] = df["text"].fillna("").astype(str).str.strip()

    n = len(df); df = df[df["text"] != ""]
    log("transcript", "drop empty segments", n, len(df))

    n = len(df); df = strip_boilerplate(df)
    log("transcript", "drop MIT licence boilerplate", n, len(df), note="intro and outro notice")

    n = len(df)
    dup = (df["lecture_no"] == df["lecture_no"].shift()) & (df["text"].str.lower() == df["text"].shift().str.lower())
    df = df[~dup]
    log("transcript", "drop consecutive duplicate segments", n, len(df), note="Whisper repetition")

    n = len(df); df = df[~((df["no_speech_prob"] > 0.6) & (df["avg_logprob"] < -1.0))]
    log("transcript", "drop likely non-speech segments", n, len(df), note="no_speech_prob > 0.6 and avg_logprob < -1")

    nxt = df.groupby("lecture_no")["start_sec"].shift(-1)
    overlap = nxt.notna() & (df["end_sec"] > nxt)
    df.loc[overlap, "end_sec"] = nxt[overlap]
    n = len(df); df = df[df["end_sec"] > df["start_sec"]]
    log("transcript", "clip overlapping timestamps / drop zero-length", n, len(df), int(overlap.sum()))

    before = df["text"]
    df["text"] = df["text"].str.replace(FILLERS, "", regex=True).str.strip()
    log("transcript", "remove filler words (um, uh, hmm)", len(df), len(df), int((before != df["text"]).sum()))

    before = df["text"].copy()
    for pattern, canonical in TERMS:
        df["text"] = df["text"].str.replace(pattern, canonical, regex=True)
    log("transcript", "normalise technical terms and names", len(df), len(df), int((before != df["text"]).sum()),
        "k-means, k-nearest, KNN, AUROC, ROC, PyLab, Guttag")

    n = len(df); df = df[df["text"] != ""]
    log("transcript", "drop segments left empty", n, len(df))

    df["words"] = df["text"].str.split().str.len()
    quality("transcript", raw, df, transcript_issues)
    return df[["lecture_no", "seg_id", "start_sec", "end_sec", "text", "words"]]


# ---------- OCR ----------

def ocr_issues(df: pd.DataFrame) -> dict:
    text = df["text"].fillna("").astype(str)
    return {
        "empty_text": text.str.strip() == "",
        "low_confidence": df["score"] < OCR_MIN_SCORE,
        "footer_or_page_number": text.str.match(OCR_FOOTER),
        "too_short": text.str.count(r"[A-Za-z0-9]") < 2,
        "repeated_line_in_slide": df.assign(t=text.str.lower().str.strip()).duplicated(["group_id", "t"]),
        "zero_for_o_inside_word": text.str.contains(r"(?<=[A-Za-z])0(?=[A-Za-z])"),
        "extra_whitespace": text.str.contains(r"\s{2,}|^\s|\s$"),
    }


def clean_ocr_lines() -> pd.DataFrame:
    raw = pd.read_csv(INTERIM / "ocr_raw.csv")
    df = raw.copy()
    df["text"] = df["text"].fillna("").astype(str)

    n = len(df); df = df[df["text"].str.strip() != ""]
    log("ocr_lines", "drop empty lines", n, len(df))

    n = len(df); df = df[df["score"] >= OCR_MIN_SCORE]
    log("ocr_lines", f"drop low-confidence lines (score < {OCR_MIN_SCORE})", n, len(df))

    n = len(df); df = df[~df["text"].str.match(OCR_FOOTER)]
    log("ocr_lines", "drop slide footers and page numbers", n, len(df), note="e.g. '6.0002 LECTURE 13', '27'")

    n = len(df); df = df[df["text"].str.count(r"[A-Za-z0-9]") >= 2]
    log("ocr_lines", "drop fragments under 2 characters", n, len(df))

    before = df["text"]
    df["text"] = (df["text"].str.replace(r"(?<=[A-Za-z])0(?=[A-Za-z])", "o", regex=True)
                  .str.replace(r"\s+", " ", regex=True).str.strip())
    log("ocr_lines", "fix 0->o inside words, collapse whitespace", len(df), len(df), int((before != df["text"]).sum()))

    n = len(df)
    df = df[~df.assign(t=df["text"].str.lower()).duplicated(["group_id", "t"])]
    log("ocr_lines", "collapse repeated lines within a slide", n, len(df),
        note="mostly table cells such as 'True', '0', '1.414'")

    quality("ocr_lines", raw, df, ocr_issues)
    return df


def build_slides(lines: pd.DataFrame, frames: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per distinct slide. Consecutive OCR groups with the same title and overlapping text
    (a slide interrupted by a speaker shot, or revealed bullet by bullet) become one slide."""
    groups = (frames.groupby(["lecture_no", "group_id"])
              .agg(first_sec=("t_sec", "min"), last_sec=("t_sec", "max"), n_frames=("t_sec", "size")).reset_index())
    text = (lines.sort_values(["group_id", "line_no"]).groupby("group_id")
            .agg(title=("text", "first"), text=("text", " ".join), mean_score=("score", "mean")))
    groups = groups.join(text, on="group_id")
    groups["title"] = groups["title"].fillna("(no readable text)")
    groups["text"] = groups["text"].fillna("")

    slide_ids, sid, prev = [], -1, None
    for g in groups.itertuples():
        same = (prev is not None and g.lecture_no == prev.lecture_no
                and fuzz.ratio(g.title.lower(), prev.title.lower()) >= 90
                and fuzz.token_set_ratio(g.text, prev.text) >= 90)
        sid += 0 if same else 1
        slide_ids.append(sid)
        prev = g
    groups["slide_id"] = slide_ids

    longest = groups.loc[groups["text"].str.len().groupby(groups["slide_id"]).idxmax()].set_index("slide_id")
    slides = groups.groupby("slide_id").agg(lecture_no=("lecture_no", "first"), first_sec=("first_sec", "min"),
                                            last_sec=("last_sec", "max"), n_frames=("n_frames", "sum"),
                                            n_groups=("group_id", "size"), mean_score=("mean_score", "mean"))
    slides["last_sec"] += 5  # a frame stands for the 5 s that follow it
    slides["on_screen_sec"] = slides.pop("n_frames") * 5
    slides = slides.join(longest[["title", "text"]])
    slides["words"] = slides["text"].str.split().str.len().fillna(0).astype(int)
    slides["mean_score"] = slides["mean_score"].round(4)
    log("slides", "merge OCR groups into distinct slides", len(groups), len(slides),
        note="same title (ratio>=90) and overlapping text (token_set>=90)")
    frames = frames.merge(groups[["group_id", "slide_id"]], on="group_id", validate="many_to_one")
    return slides.reset_index(), frames


def quality(table: str, raw: pd.DataFrame, clean: pd.DataFrame, check) -> None:
    raw_q, clean_q = check(raw), check(clean)
    row = lambda name, r, c: {"table": table, "check": name,  # noqa: E731
                              "raw_count": int(r.sum()), "raw_pct": round(100 * r.sum() / len(raw), 2),
                              "clean_count": int(c.sum()), "clean_pct": round(100 * c.sum() / max(len(clean), 1), 2)}
    for name in raw_q:
        quality_rows.append(row(name, raw_q[name], clean_q[name]))
    # A row can fail several checks, so the total counts rows with at least one issue.
    any_raw = pd.concat(raw_q, axis=1).any(axis=1)
    any_clean = pd.concat(clean_q, axis=1).any(axis=1) if len(clean) else pd.Series(dtype=bool)
    quality_rows.append(row("TOTAL rows with any issue", any_raw, any_clean))


quality_rows: list[dict] = []


def main() -> None:
    transcript = clean_transcript()
    transcript.to_csv(INTERIM / "transcript_clean.csv", index=False)

    lines = clean_ocr_lines()
    lines.to_csv(INTERIM / "ocr_lines_clean.csv", index=False)
    frames = pd.read_csv(INTERIM / "slide_frames.csv").drop(columns="slide_id", errors="ignore")
    slides, frames = build_slides(lines, frames)
    slides.to_csv(INTERIM / "slides_clean.csv", index=False)
    frames.to_csv(INTERIM / "slide_frames.csv", index=False)

    (ROOT / "reports").mkdir(exist_ok=True)
    pd.DataFrame(log_rows).to_csv(ROOT / "reports/cleaning_log.csv", index=False)
    pd.DataFrame(quality_rows).to_csv(ROOT / "reports/data_quality.csv", index=False)
    print(pd.DataFrame(log_rows).to_string(index=False))
    print()
    print(pd.DataFrame(quality_rows).to_string(index=False))


if __name__ == "__main__":
    main()
