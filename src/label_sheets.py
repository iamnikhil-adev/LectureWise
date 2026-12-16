"""Stage 2a: sample frames for labelling and lay them out as numbered contact sheets.

Writes data/labels/label_sample.csv (sample_id, lecture_no, t_sec, frame_path, sheet) and
data/interim/label_sheets/sheet_NN.jpg (6 x 5 grid, each tile tagged with its sample_id).
Labels go in data/labels/frame_labels.csv (sample_id, label) with label in: slide, code, speaker, blank.
Run: .venv\\Scripts\\python.exe src\\label_sheets.py
"""
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PER_LECTURE, COLS, ROWS, TILE_W, TILE_H, STRIP = 60, 6, 5, 320, 180, 26


def main() -> None:
    manifest = pd.read_csv(ROOT / "data" / "interim" / "frames_manifest.csv")
    sample = (manifest.groupby("lecture_no").sample(PER_LECTURE, random_state=42)
              .sort_values(["lecture_no", "t_sec"]).reset_index(drop=True))
    # Title cards and black frames only appear at each lecture's start and end, so a random
    # sample barely sees them. Add the first and last 3 frames of each lecture on a final sheet.
    by_lecture = manifest.groupby("lecture_no")
    edges = pd.concat([by_lecture.head(3), by_lecture.tail(3)]).sort_values(["lecture_no", "t_sec"])
    edges = edges[~edges["frame_path"].isin(sample["frame_path"])]
    per_sheet = COLS * ROWS
    sample = pd.concat([sample, edges], ignore_index=True)
    sample.insert(0, "sample_id", range(len(sample)))
    sample["sheet"] = sample["sample_id"] // per_sheet

    out_dir = ROOT / "data" / "interim" / "label_sheets"
    out_dir.mkdir(parents=True, exist_ok=True)
    for sheet, group in sample.groupby("sheet"):
        canvas = np.full((ROWS * (TILE_H + STRIP), COLS * TILE_W, 3), 255, np.uint8)
        for k, r in enumerate(group.itertuples()):
            y, x = (k // COLS) * (TILE_H + STRIP), (k % COLS) * TILE_W
            tile = cv2.resize(cv2.imread(str(ROOT / r.frame_path)), (TILE_W - 4, TILE_H))
            canvas[y + STRIP:y + STRIP + TILE_H, x + 2:x + TILE_W - 2] = tile
            cv2.putText(canvas, f"#{r.sample_id}", (x + 6, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 200), 2)
        cv2.imwrite(str(out_dir / f"sheet_{sheet:02d}.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 88])

    (ROOT / "data" / "labels").mkdir(parents=True, exist_ok=True)
    sample.to_csv(ROOT / "data" / "labels" / "label_sample.csv", index=False)
    print(f"{len(sample)} frames on {sample['sheet'].nunique()} sheets in {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
