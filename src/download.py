"""Stage 1a: download each lecture in data/sources.csv.

Saves 720p video (no audio), audio, the slide PDF and the human transcript into data/raw/.
Files already present are skipped, so the script can be re-run after a failure.
Run: .venv\\Scripts\\python.exe src\\download.py
"""
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
VIDEOS, AUDIO, SLIDES, TRANSCRIPTS = (RAW / d for d in ("videos", "audio", "slides", "transcripts"))


def fetch(url: str, dest: Path, magic: bytes = b"") -> None:
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    if magic and not r.content.startswith(magic):
        raise RuntimeError(f"{url} did not return the expected file type")
    dest.write_bytes(r.content)


def slides_pdf_url(page_url: str) -> str:
    """OCW resource pages link to the PDF under a hashed name, so read it from the page."""
    html = requests.get(page_url, timeout=60).text
    match = re.search(r'href="([^"]+\.pdf)"', html)
    if not match:
        raise RuntimeError(f"No PDF link found on {page_url}")
    return urljoin(page_url, match.group(1))


def youtube(video_id: str, fmt: str, dest: Path) -> None:
    opts = {"format": fmt, "outtmpl": str(dest.with_suffix(".%(ext)s")), "quiet": True, "no_warnings": True,
            "noprogress": True, "retries": 10, "fragment_retries": 10}
    # YouTube sometimes answers 403 on a stream URL; a fresh extraction gets a new URL.
    for attempt in range(3):
        try:
            with YoutubeDL(opts) as ydl:
                ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
            break
        except DownloadError:
            if attempt == 2:
                raise
            time.sleep(10)
    if not dest.exists():
        raise RuntimeError(f"Download for {video_id} did not produce {dest.name}")


def main() -> None:
    for d in (VIDEOS, AUDIO, SLIDES, TRANSCRIPTS):
        d.mkdir(parents=True, exist_ok=True)

    for row in pd.read_csv(ROOT / "data" / "sources.csv").itertuples():
        stem = f"lec{row.lecture_no}"
        # Video and audio come as separate streams, so no ffmpeg is needed to merge them.
        jobs = [
            (VIDEOS / f"{stem}.mp4", lambda p: youtube(row.youtube_id, "136/bestvideo[height<=720][ext=mp4]", p)),
            (AUDIO / f"{stem}.m4a", lambda p: youtube(row.youtube_id, "140/bestaudio[ext=m4a]", p)),
            (SLIDES / f"{stem}.pdf", lambda p: fetch(slides_pdf_url(row.slides_page), p, magic=b"%PDF")),
            (TRANSCRIPTS / f"{stem}.srt", lambda p: fetch(row.transcript_srt, p)),
        ]
        for path, get in jobs:
            if not path.exists():
                get(path)
        sizes = ", ".join(f"{p.suffix[1:]} {p.stat().st_size / 1e6:.1f} MB" for p, _ in jobs)
        print(f"{stem}: {sizes}", flush=True)


if __name__ == "__main__":
    main()
