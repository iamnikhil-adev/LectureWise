"""Stage 4: transcribe each lecture's audio on the GPU with faster-whisper.

Writes data/interim/asr/lecNN.csv: lecture_no, seg_id, start_sec, end_sec, text, avg_logprob, no_speech_prob.
Lectures already transcribed are skipped. Also logs runtime per lecture to reports/runtime.csv.
Run: .venv\\Scripts\\python.exe src\\transcribe.py [model]   (default large-v3-turbo)
"""
import sys
import time
from pathlib import Path

import pandas as pd
import torch  # noqa: F401  loads the CUDA/cuDNN DLLs that ctranslate2 needs on Windows
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "data" / "raw" / "audio"
OUT = ROOT / "data" / "interim" / "asr"
RUNTIME = ROOT / "reports" / "runtime.csv"


def log_runtime(stage: str, lecture_no: int, seconds: float, audio_min: float) -> None:
    row = pd.DataFrame([{"stage": stage, "lecture_no": lecture_no, "seconds": round(seconds, 1), "media_min": round(audio_min, 1)}])
    row.to_csv(RUNTIME, mode="a", header=not RUNTIME.exists(), index=False)


def main(model_name: str = "large-v3-turbo") -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    RUNTIME.parent.mkdir(exist_ok=True)
    model = None
    for row in pd.read_csv(ROOT / "data" / "sources.csv").itertuples():
        out = OUT / f"lec{row.lecture_no}.csv"
        audio = AUDIO / f"lec{row.lecture_no}.m4a"
        if out.exists() or not audio.exists():
            continue
        model = model or WhisperModel(model_name, device="cuda", compute_type="int8_float16")
        t0 = time.perf_counter()
        segments, info = model.transcribe(str(audio), language="en", vad_filter=True, beam_size=5)
        rows = [{"lecture_no": row.lecture_no, "seg_id": i, "start_sec": round(s.start, 2), "end_sec": round(s.end, 2),
                 "text": s.text.strip(), "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3)}
                for i, s in enumerate(segments)]
        elapsed = time.perf_counter() - t0
        pd.DataFrame(rows).to_csv(out, index=False)
        log_runtime(f"asr_{model_name}", row.lecture_no, elapsed, info.duration / 60)
        print(f"lec{row.lecture_no}: {len(rows)} segments, {info.duration / 60:.1f} min audio in {elapsed:.0f} s", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
