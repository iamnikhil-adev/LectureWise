"""Stage 3: read the text on slide frames with PaddleOCR (CPU, PP-OCRv5 mobile models).

A slide usually stays on screen across several 5 s frames, so consecutive near-identical slide
frames are grouped and only the first frame of each group is OCR'd.
Writes data/interim/slide_frames.csv (lecture_no, t_sec, group_id) and
data/interim/ocr_raw.csv (lecture_no, group_id, t_sec, line_no, text, score).
Run after frame_classifier.py: .venv\\Scripts\\python.exe src\\ocr_slides.py
"""
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from paddleocr import PaddleOCR

ROOT = Path(__file__).resolve().parents[1]
SAME_SLIDE_DIFF = 4.0  # mean absolute pixel difference (0-255) on a 96x54 greyscale thumbnail


def thumb(path: str) -> np.ndarray:
    return cv2.resize(cv2.imread(str(ROOT / path), cv2.IMREAD_GRAYSCALE), (96, 54)).astype(np.float32)


def group_slides(slides: pd.DataFrame) -> pd.Series:
    """New group when a slide frame isn't the next 5 s frame, or looks different from the previous one."""
    group_ids, gid, prev = [], -1, None
    for r in slides.itertuples():
        img = thumb(r.frame_path)
        if prev is None or r.lecture_no != prev[0] or r.t_sec - prev[1] > 5 or np.abs(img - prev[2]).mean() > SAME_SLIDE_DIFF:
            gid += 1
        group_ids.append(gid)
        prev = (r.lecture_no, r.t_sec, img)
    return pd.Series(group_ids, index=slides.index)


def main() -> None:
    frames = pd.read_csv(ROOT / "data/interim/frame_classes.csv")
    slides = frames[frames["pred_label"] == "slide"].sort_values(["lecture_no", "t_sec"]).copy()
    slides["group_id"] = group_slides(slides)
    slides[["lecture_no", "t_sec", "group_id"]].to_csv(ROOT / "data/interim/slide_frames.csv", index=False)
    firsts = slides.groupby("group_id").head(1)
    print(f"{len(slides)} slide frames -> {len(firsts)} groups to OCR", flush=True)

    ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
                    text_detection_model_name="PP-OCRv5_mobile_det", text_recognition_model_name="PP-OCRv5_mobile_rec")
    rows, t0 = [], time.perf_counter()
    for n, r in enumerate(firsts.itertuples(), 1):
        res = ocr.predict(str(ROOT / r.frame_path))[0]
        rows += [{"lecture_no": r.lecture_no, "group_id": r.group_id, "t_sec": r.t_sec, "line_no": i,
                  "text": text, "score": round(float(score), 4)}
                 for i, (text, score) in enumerate(zip(res["rec_texts"], res["rec_scores"]))]
        if n % 50 == 0:
            print(f"  {n}/{len(firsts)} groups", flush=True)
    elapsed = time.perf_counter() - t0
    pd.DataFrame(rows).to_csv(ROOT / "data/interim/ocr_raw.csv", index=False)
    pd.DataFrame([{"stage": f"ocr_ppocrv5_mobile_cpu_{len(firsts)}_slides", "lecture_no": "all",
                   "seconds": round(elapsed, 1), "media_min": None}]).to_csv(ROOT / "reports/runtime.csv", mode="a", header=False, index=False)
    print(f"OCR: {len(rows)} text lines from {len(firsts)} slides in {elapsed:.0f} s")


if __name__ == "__main__":
    main()
