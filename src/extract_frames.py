"""Stage 1b: save one frame every 5 seconds from each downloaded lecture video.

Writes data/interim/frames/lecNN/tSSSSS.jpg and data/interim/frames_manifest.csv
(lecture_no, t_sec, frame_path). Checks each lecture's frame count against its length.
Run after download.py: .venv\\Scripts\\python.exe src\\extract_frames.py
"""
from pathlib import Path

import cv2
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
VIDEOS = ROOT / "data" / "raw" / "videos"
FRAMES = ROOT / "data" / "interim" / "frames"
EVERY_SEC = 5


def extract(video: Path, out_dir: Path) -> list[dict]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    step = round(fps * EVERY_SEC)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows, i = [], 0
    while cap.grab():  # grab() skips the costly colour conversion for frames we don't keep
        if i % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                t_sec = round(i / fps)
                path = out_dir / f"t{t_sec:05d}.jpg"
                if not path.exists():
                    cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                rows.append({"t_sec": t_sec, "frame_path": path.relative_to(ROOT).as_posix()})
        i += 1
    cap.release()
    return rows


def main() -> None:
    sources = pd.read_csv(ROOT / "data" / "sources.csv")
    manifest = []
    for row in sources.itertuples():
        stem = f"lec{row.lecture_no}"
        rows = extract(VIDEOS / f"{stem}.mp4", FRAMES / stem)
        expected = row.duration_min * 60 / EVERY_SEC
        # duration_min is rounded to 0.1 min (6 s), so allow a couple of frames either way.
        assert abs(len(rows) - expected) <= 3, f"{stem}: {len(rows)} frames, expected about {expected:.0f}"
        print(f"{stem}: {len(rows)} frames (expected ~{expected:.0f})", flush=True)
        manifest += [{"lecture_no": row.lecture_no, **r} for r in rows]

    out = ROOT / "data" / "interim" / "frames_manifest.csv"
    pd.DataFrame(manifest).to_csv(out, index=False)
    print(f"Wrote {len(manifest)} rows to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
