"""Smoke test for the LectureWise environment. Run: .venv\\Scripts\\python.exe tests\\check_env.py"""
import numpy as np
import torch
import cv2
import pandas as pd
from faster_whisper import WhisperModel

assert torch.cuda.is_available(), "PyTorch cannot see the GPU"
print("torch", torch.__version__, "|", torch.cuda.get_device_name(0))
print("numpy", np.__version__, "| cv2", cv2.__version__, "| pandas", pd.__version__)

# Whisper on GPU: 3 s of silence should transcribe without error.
segs, _ = WhisperModel("tiny", device="cuda", compute_type="float16").transcribe(np.zeros(48000, np.float32))
list(segs)
print("faster-whisper GPU ok")

# OCR: draw known text, read it back.
from paddleocr import PaddleOCR

img = np.full((120, 640, 3), 255, np.uint8)
cv2.putText(img, "Gradient Descent", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.8, (0, 0, 0), 3)
ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False)
texts = [t for r in ocr.predict(img) for t in r["rec_texts"]]
print("OCR read:", texts)
assert any("gradient" in t.lower() for t in texts), "OCR did not read the test text"
print("ALL CHECKS PASSED")
