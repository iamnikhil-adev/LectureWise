"""Stage 6: measure the pipeline against human references and collect every headline number.

- Speech: word error rate (WER) of the raw Whisper output against MIT's human .srt transcripts.
- OCR: OCR'd slides matched to pages of MIT's slide PDFs (only pages whose PDF text is readable).
- Frame classifier, data quality and runtime: read from earlier stages.
Writes reports/metrics.csv (metric, value, unit, scope, how_measured),
reports/wer_by_lecture.csv and reports/ocr_eval_by_lecture.csv.
Run: .venv\\Scripts\\python.exe src\\evaluate.py
"""
import json
import re
from pathlib import Path

import jiwer
import pandas as pd
from pypdf import PdfReader
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"
metrics: list[dict] = []


def add(metric: str, value, unit: str, scope: str, how: str) -> None:
    metrics.append({"metric": metric, "value": value, "unit": unit, "scope": scope, "how_measured": how})


def norm_words(text: str) -> str:
    """Basic normalisation for WER: lower case, hyphens to spaces, drop punctuation."""
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9' ]+", " ", text).replace("'", "")
    return re.sub(r"\s+", " ", text).strip()


def srt_text(path: Path) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    # Drop cue numbers and timing lines; empty cues make block-based splitting unreliable.
    text = " ".join(l for l in lines if "-->" not in l and not l.strip().isdigit())
    text = re.sub(r"\[[^\]]*\]", " ", text)                 # [LAUGHTER], [INAUDIBLE]
    return re.sub(r"\b[A-Z][A-Z .'-]{2,}:\s", " ", text)     # speaker labels such as GUTTAG:


def evaluate_wer(lectures: list[int]) -> None:
    refs, hyps, rows = [], [], []
    for n in lectures:
        ref = norm_words(srt_text(RAW / "transcripts" / f"lec{n}.srt"))
        hyp = norm_words(" ".join(pd.read_csv(ROOT / f"data/interim/asr/lec{n}.csv")["text"].astype(str)))
        out = jiwer.process_words(ref, hyp)
        rows.append({"lecture_no": n, "ref_words": len(ref.split()), "wer": round(out.wer, 4),
                     "substitutions": out.substitutions, "deletions": out.deletions, "insertions": out.insertions})
        refs.append(ref); hyps.append(hyp)
    pd.DataFrame(rows).to_csv(REPORTS / "wer_by_lecture.csv", index=False)
    total = jiwer.process_words(refs, hyps)
    add("speech_wer", round(100 * total.wer, 2), "%", f"{len(lectures)} lectures, {sum(r['ref_words'] for r in rows)} reference words",
        "Whisper large-v3-turbo raw output vs MIT human .srt; lower-case, punctuation removed; numbers not normalised")


def pdf_pages(n: int) -> list[dict]:
    pages = []
    for i, page in enumerate(PdfReader(RAW / "slides" / f"lec{n}.pdf").pages):
        text = page.extract_text() or ""
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        letters = sum(c.isalpha() for c in text)
        # Fonts without a character map come out as /g12/g34 glyph codes; those pages can't be a reference.
        readable = bool(lines) and not re.search(r"/g\d+", text) and letters / max(len(text), 1) > 0.5
        pages.append({"page": i + 1, "readable": readable, "title": lines[0] if lines else "",
                      "nospace": re.sub(r"\s+", "", text.lower()),
                      "body_words": re.findall(r"[a-z]{2,}", " ".join(lines[1:]).lower())})
    return pages


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s.lower())


def evaluate_ocr(lectures: list[int]) -> None:
    slides = pd.read_csv(ROOT / "data/interim/slides_clean.csv").fillna({"title": "", "text": ""})
    rows, matched_all = [], []
    for n in lectures:
        pages = pdf_pages(n)
        good = [p for p in pages if p["readable"]]
        lec = slides[slides["lecture_no"] == n]
        matched = []
        for s in lec.itertuples() if good else []:
            title = squash(s.title)
            cands = [p for p in good if title and fuzz.ratio(title, squash(p["title"])) >= 85]
            body_words = re.findall(r"[a-z]{2,}", s.text[len(s.title):].lower())
            if not cands:
                continue
            # Several pages can share a title ("An Example"); take the one whose text best contains the body.
            best = max(cands, key=lambda p: sum(w in p["nospace"] for w in body_words))
            ocr_nospace = squash(s.text)
            matched.append({"title_exact": title == squash(best["title"]),
                            "title_char_acc": 1 - Levenshtein.normalized_distance(title, squash(best["title"])),
                            # Recall against the PDF text layer; words inside images are not in it.
                            "body_words": len(best["body_words"]),
                            "body_words_found": sum(w in ocr_nospace for w in best["body_words"])})
        m = pd.DataFrame(matched)
        rows.append({"lecture_no": n, "pdf_pages": len(pages), "readable_pages": len(good), "ocr_slides": len(lec),
                     "matched_slides": len(m),
                     "title_exact_rate": round(m["title_exact"].mean(), 4) if len(m) else None,
                     "title_char_accuracy": round(m["title_char_acc"].mean(), 4) if len(m) else None,
                     "body_word_recall": round(m["body_words_found"].sum() / max(m["body_words"].sum(), 1), 4) if len(m) else None})
        matched_all.append(m)
    by_lec = pd.DataFrame(rows)
    by_lec.to_csv(REPORTS / "ocr_eval_by_lecture.csv", index=False)

    m = pd.concat(matched_all)
    evaluable = by_lec.loc[by_lec["readable_pages"] > 0, "ocr_slides"].sum()
    scope = f"{len(m)} slides matched to PDF pages, lectures with readable PDFs"
    add("pdf_pages_readable", round(100 * by_lec["readable_pages"].sum() / by_lec["pdf_pages"].sum(), 1), "%",
        f"{by_lec['pdf_pages'].sum()} PDF pages", "pypdf text extraction; pages with glyph codes or <50% letters are unreadable")
    add("ocr_slides_matched_to_pdf", round(100 * len(m) / max(evaluable, 1), 1), "%", f"{evaluable} OCR'd slides",
        "OCR title vs PDF page title, ratio >= 85 after removing whitespace")
    add("ocr_title_exact_match", round(100 * m["title_exact"].mean(), 1), "%", scope, "whitespace-insensitive, case-insensitive")
    add("ocr_title_char_accuracy", round(100 * m["title_char_acc"].mean(), 1), "%", scope, "1 - normalised Levenshtein distance")
    add("ocr_body_word_recall", round(100 * m["body_words_found"].sum() / m["body_words"].sum(), 1), "%", scope,
        "share of the PDF page's body words (2+ letters) found in the OCR text; slides revealed bullet by bullet can lower it")


def main() -> None:
    lectures = pd.read_csv(ROOT / "data/sources.csv")["lecture_no"].tolist()
    REPORTS.mkdir(exist_ok=True)

    frames = pd.read_csv(ROOT / "data/interim/frames_manifest.csv")
    asr = pd.read_csv(REPORTS / "runtime.csv")
    speech = asr[asr["stage"].str.startswith("asr_")].drop_duplicates("lecture_no", keep="last")
    add("lecture_hours_processed", round(speech["media_min"].sum() / 60, 2), "hours", f"{len(lectures)} lectures", "audio length")
    add("frames_extracted", len(frames), "frames", "1 frame every 5 s", "OpenCV")

    clf = json.loads((REPORTS / "classifier_metrics.json").read_text())
    add("frame_classifier_accuracy", round(100 * clf["accuracy"], 1), "%", f"{clf['n_labelled']} labelled frames",
        clf["method"])
    add("frame_classifier_macro_f1", round(clf["macro_f1"], 3), "score 0-1", f"{clf['n_labelled']} labelled frames",
        "macro average over slide / code / speaker / other")

    evaluate_wer(lectures)
    evaluate_ocr(lectures)

    add("speech_realtime_factor", round(speech["media_min"].sum() * 60 / speech["seconds"].sum(), 1), "x real time",
        "RTX 5070 Laptop GPU", "audio seconds / transcription seconds")
    ocr = asr[asr["stage"].str.startswith("ocr_")].tail(1)
    if len(ocr):
        add("ocr_seconds", float(ocr["seconds"].iloc[0]), "s", ocr["stage"].iloc[0], "CPU, one frame per slide group")

    dq = pd.read_csv(REPORTS / "data_quality.csv")
    for t in dq[dq["check"].str.startswith("TOTAL")].itertuples():
        add(f"{t.table}_issues_raw", t.raw_pct, "% of rows", t.table, "sum of row-level checks in clean.py")
        add(f"{t.table}_issues_clean", t.clean_pct, "% of rows", t.table, "same checks after cleaning")

    out = pd.DataFrame(metrics)
    out.to_csv(REPORTS / "metrics.csv", index=False)
    print(out[["metric", "value", "unit", "scope"]].to_string(index=False))
    print(pd.read_csv(REPORTS / "wer_by_lecture.csv").to_string(index=False))
    print(pd.read_csv(REPORTS / "ocr_eval_by_lecture.csv").to_string(index=False))


if __name__ == "__main__":
    main()
