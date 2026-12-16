# LectureWise

Turns lecture recordings into a clean, analysable dataset and a Power BI dashboard: what each minute of a lecture covers, how fast the lecturer speaks, and when slides change. Everything runs locally on free tools.

Data: five lectures (11–15) of MIT OpenCourseWare **6.0002 Introduction to Computational Thinking and Data Science**, Fall 2016. That's 4.1 hours of video.

Project page: https://iamnikhil-adev.github.io/LectureWise/ (source in `index.html` and `site/`; design studies in `site/directions/`).

![Power BI dashboard: topic coverage](reports/powerbi_topic_coverage.jpg)

The full 4-page dashboard is in [reports/LectureWise_dashboard.pdf](reports/LectureWise_dashboard.pdf). Its source is in `powerbi/`.

## Results

All numbers are measured by `src/evaluate.py` and stored in `reports/metrics.csv`. Every model is evaluated against a human-made reference.

| Stage | Method | Result |
|---|---|---|
| Frame classifier (slide / code / speaker / other) | MobileNetV3-Small fine-tuned on 327 labelled frames, **leave-one-lecture-out** cross-validation | **99.7% accuracy**, macro F1 **0.99** |
| Speech-to-text | faster-whisper `large-v3-turbo` on an RTX 5070 Laptop GPU | **3.54% WER** against MIT's human transcripts (33,211 words); **18.5×** real time |
| Slide OCR | PaddleOCR PP-OCRv5 mobile (CPU) on 228 unique slide views, 237 s | Titles: **93.8%** exact, **99.7%** character accuracy; body text: **74.7%** of the PDF's words recovered. Measured on the 64 slides that could be matched to a readable PDF page |
| Cleaning: OCR lines | footers, page numbers, low-confidence lines, fragments, repeated cells, 0→o fixes | 4,423 → 2,647 lines; rows with at least one issue **40.8% → 0%** |
| Cleaning: transcript | licence boilerplate, repeats, overlaps, term and name normalisation | 4,252 → 4,213 segments; rows with an issue **1.2% → 0%** |
| Star schema | 1 fact table (one row per lecture-minute), 3 dimensions, 2 drill-through tables | 248 lecture-minutes, 149 distinct slides, 4,213 timed transcript segments, 8 DAX measures |

Step-by-step row counts are in `reports/cleaning_log.csv`; the before/after checks are in `reports/data_quality.csv`.

What the data shows:
- Lecture 11, with a different lecturer, runs at **187 words per minute**. Lectures 12–15 run at 119–125.
- Slides fill the screen **31%** of the time, the lecturer **64%**, and live code demos **3.6%**.
- The topic timeline follows the syllabus. Lecture 14 moves from classification to statistical sins at about minute 25, and lecture 15 wraps up the course from about minute 29.

### Limits

- **Frame labels.** The 327 training labels were assigned by visual review of contact sheets, by a single labeller. Spot-check them in `data/interim/label_sheets/` against `data/labels/frame_labels.csv` before quoting the classifier figures. The `code` class has only 15 examples.
- **OCR reference.** Only 44% of the PDF pages have extractable text; lecture 11's PDF uses fonts without a character map. OCR accuracy is therefore measured on lectures 12–15. Words inside images (tables, charts) are not in the PDF's text layer, so the score uses recall of the text layer. Lecture 14's recall is lower (44%) because many of its slides were captured half-revealed.
- **Topics.** Topics come from keyword rules over speech and slide text. Of the 248 minutes, 224 were matched by keywords; the other 24 kept the previous minute's topic. Topic accuracy has not been checked against a hand-labelled timeline.
- **WER reference.** The WER is computed on lower-cased, punctuation-free text. Numbers are not normalised ("two" vs "2"), which slightly inflates the error.

## Pipeline

| Step | Script | Output |
|---|---|---|
| 1. Download video, audio, slide PDFs and human transcripts | `src/download.py` | `data/raw/` |
| 2. Extract one frame every 5 s (OpenCV) | `src/extract_frames.py` | `data/interim/frames/`, `frames_manifest.csv` |
| 3. Transcribe on the GPU | `src/transcribe.py` | `data/interim/asr/lecNN.csv` |
| 4. Contact sheets for labelling | `src/label_sheets.py` | `data/interim/label_sheets/`, `data/labels/label_sample.csv` |
| 5. Train, cross-validate and apply the frame classifier | `src/frame_classifier.py` | `models/frame_clf.pt`, `frame_classes.csv`, `reports/classifier_metrics.json` |
| 6. Group slide frames, OCR one frame per slide | `src/ocr_slides.py` | `slide_frames.csv`, `ocr_raw.csv` |
| 7. Clean the transcript and OCR, merge into distinct slides | `src/clean.py` | `*_clean.csv`, `reports/cleaning_log.csv`, `reports/data_quality.csv` |
| 8. Assign topics, build the star schema | `src/build_model.py` | `data/processed/*.csv` |
| 9. Evaluate against human references | `src/evaluate.py` | `reports/metrics.csv`, `wer_by_lecture.csv`, `ocr_eval_by_lecture.csv` |
| 10. Static dashboard preview | `src/preview.py` | `reports/dashboard_preview.png` |

Run them in order from the project folder, for example `.\.venv\Scripts\python.exe src\clean.py`. Steps 1–3 and 5–6 skip work already done.

## Power BI dashboard

Open `powerbi/LectureWise.pbip` in Power BI Desktop (free, Microsoft Store) and click Refresh. `powerbi/make_pbip.py` generates the whole project as text: 7 tables, 7 relationships, the 8 measures in [powerbi/measures.dax](powerbi/measures.dax), 4 pages and 21 visuals. See [powerbi/BUILD.md](powerbi/BUILD.md).

| Page | Shows |
|---|---|
| Overview | KPI cards, pipeline quality table, minutes by topic |
| Topic coverage | Minutes per topic per lecture, topic share, minute-by-minute topic timeline |
| Pace | Words per minute over time, by lecture part, by topic, and slide screen share |
| Slides and transcript | Every slide and spoken line, filterable by topic and lecture, linked to that second of the YouTube video |

Screenshots: [overview](reports/powerbi_overview.jpg), [topic coverage](reports/powerbi_topic_coverage.jpg), [pace](reports/powerbi_pace.jpg), [slides and transcript](reports/powerbi_slides_transcript.jpg), [pipeline quality](reports/powerbi_quality.jpg).

"Publish to web" needs a paid account, so the dashboard is shared as the PDF export. `reports/dashboard_preview.png` is a matplotlib version of the main visuals, made by `src/preview.py`.

One finding from the Pace page: lecturers speak 20–30 words per minute faster than their own average on ML fundamentals and distance metrics, and slower on logistic regression and statistical sins.

## Setup (Windows, NVIDIA GPU)

Needs Python 3.13; Python 3.14 lacks wheels for some of these libraries.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tests\check_env.py
.\.venv\Scripts\python.exe tests\test_pipeline.py
```

`check_env.py` should end with `ALL CHECKS PASSED`; it checks the GPU, Whisper and OCR. `test_pipeline.py` should end with `ALL TESTS PASSED`; it checks the cleaning, topic and evaluation logic.

Notes:
- PyTorch uses the CUDA 12.8 build, the minimum for RTX 50-series GPUs.
- faster-whisper needs `av` 14.x. PyAV 15+ breaks its audio decoding.
- PaddleOCR runs on the **CPU build** of PaddlePaddle. Its GPU builds for RTX 50-series on Windows are dev-only and need Python 3.12 or older. Only one frame per unique slide is OCR'd, so the CPU is fast enough.
- Install only `opencv-contrib-python`. PaddleOCR depends on it, and adding `opencv-python` as well makes the two overwrite each other's `cv2` files.

## Folders

| Folder | Contents |
|---|---|
| `data/raw/` | Downloaded videos, audio, PDFs, transcripts (not committed) |
| `data/interim/` | Frames, raw ASR and OCR, cleaned intermediate tables (not committed) |
| `data/labels/` | Frame labels for the classifier |
| `data/processed/` | Star schema for Power BI |
| `src/` | One script per pipeline stage |
| `models/` | Trained classifier weights (not committed) |
| `powerbi/` | Power BI project (`LectureWise.pbip`), its generator, DAX measures |
| `reports/` | Metrics, cleaning log, dashboard PDF and screenshots |
| `tests/` | Environment check and logic tests |

## Resume bullets

Every figure below comes from `reports/metrics.csv`.

- Built an end-to-end lecture analytics pipeline (OpenCV, PyTorch, faster-whisper, PaddleOCR, pandas, Power BI) that turns 4.1 hours of lecture video into a minute-level star schema with 8 DAX measures and slide-level drill-through.
- Fine-tuned a MobileNetV3 frame classifier (slide / code / speaker / other) on a laptop GPU. It reached 99.7% accuracy and 0.99 macro F1 under leave-one-lecture-out cross-validation, which prevents leakage from near-duplicate frames.
- Transcribed lectures at 18.5× real time on an RTX 5070 with 3.54% word error rate against human transcripts (33K words).
- Cleaned the OCR and transcript data with logged, step-by-step rules: rows with quality issues fell from 40.8% to 0%. OCR'd slide titles matched the source PDFs with 99.7% character accuracy.

## Licence and credits

Lecture content © MIT, from MIT OpenCourseWare 6.0002 (Fall 2016): Prof. Eric Grimson, Prof. John Guttag and Dr. Ana Bell. It is used under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The derived data in `data/processed/` is shared under the same licence, for non-commercial use with attribution. Videos are not redistributed.
