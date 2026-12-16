# LectureWise

**Four hours of MIT lectures, turned into data you can query minute by minute.**

LectureWise watches, listens to and reads five lectures from MIT OpenCourseWare **6.0002 Introduction to Computational Thinking and Data Science** (Fall 2016, lectures 11 to 15). It produces a cleaned star schema and a five-page Power BI report showing what each minute covers, how fast the lecturer talks, and when the slides change. Every model is scored against a human-made reference, and everything runs locally on free tools and one laptop GPU.

[![Speech WER 3.54%](https://img.shields.io/badge/speech_WER-3.54%25-5AA2C6)](reports/wer_by_lecture.csv)
[![Frame classifier 99.7%](https://img.shields.io/badge/frame_classifier-99.7%25-67ACAC)](reports/classifier_metrics.json)
[![OCR titles 99.7% chars](https://img.shields.io/badge/OCR_title_chars-99.7%25-AA9DC5)](reports/ocr_eval_by_lecture.csv)
[![Bad rows 40.8% to 0%](https://img.shields.io/badge/bad_OCR_rows-40.8%25_→_0%25-F78D9B)](reports/data_quality.csv)
[![Licence](https://img.shields.io/badge/licence-MIT_+_CC_BY--NC--SA-AEADA6)](LICENSE)

**[Open the project page](https://iamnikhil-adev.github.io/LectureWise/)** · [Dashboard PDF](reports/LectureWise_dashboard.pdf) · [All metrics](reports/metrics.csv)

[![LectureWise project page: 248 minutes of lecture, one bar each](docs/screenshots/site-hero.jpg)](https://iamnikhil-adev.github.io/LectureWise/)

## The data in numbers

| | |
|---:|---|
| **4.1 hours** | of lecture video across 5 lectures (246 media minutes) |
| **2,955** | video frames extracted, one every 5 seconds |
| **327** | frames labelled by hand to train and test the classifier |
| **33,211** | words in MIT's human transcripts, used as the speech reference |
| **169** | slide PDF pages checked against the OCR |
| **4,423 → 2,647** | OCR lines before and after cleaning |
| **4,213** | timed transcript segments in the final model |
| **149** | distinct slides, each linked to the second it appears in the video |
| **248** | lecture-minutes in the fact table, one row each |

## Results, with proof

Every figure below is produced by `src/evaluate.py` and stored in [`reports/metrics.csv`](reports/metrics.csv). The file linked in each row has the raw numbers.

| Stage | Method | Measured against | Result |
|---|---|---|---|
| **Hear**: speech to text | faster-whisper `large-v3-turbo` on an RTX 5070 Laptop GPU | MIT's human `.srt` transcripts, 33,211 words | **3.54% word error rate**, at **18.5×** real time ([per lecture](reports/wer_by_lecture.csv)) |
| **See**: frame classifier | MobileNetV3-Small fine-tuned on 327 frames (slide / code / speaker / other) | Hand labels, **leave-one-lecture-out** cross-validation | **99.7% accuracy**, macro F1 **0.99** ([details](reports/classifier_metrics.json)) |
| **Read**: slide OCR | PaddleOCR PP-OCRv5 mobile, CPU, one frame per slide, 237 s | Text layer of MIT's slide PDFs, 64 matched slides | Titles **93.8%** exact, **99.7%** of characters right; **74.7%** of body words found ([per lecture](reports/ocr_eval_by_lecture.csv)) |
| **Clean**: OCR lines | footers, page numbers, low-confidence reads, fragments, repeated cells | Row-level checks in `clean.py` | Rows with an issue: **40.8% → 0%** ([checks](reports/data_quality.csv), [log](reports/cleaning_log.csv)) |
| **Clean**: transcript | licence boilerplate, repeats, overlaps, term and name normalisation | Same checks | Rows with an issue: **1.22% → 0%** |
| **Model**: star schema | 1 fact table, 3 dimensions, 2 drill-through tables, 8 DAX measures | | 248 minutes, 149 slides, 4,213 segments |

### Speech recognition, lecture by lecture

| Lecture | Reference words | WER | Substitutions | Deletions | Insertions | Audio | Transcribed in | Speed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L11 Introduction to machine learning | 9,593 | 2.98% | 122 | 81 | 83 | 51.5 min | 176.5 s | 17.5× |
| L12 Clustering | 6,002 | 2.53% | 58 | 56 | 38 | 50.7 min | 136.2 s | 22.3× |
| L13 Classification | 6,085 | 4.78% | 91 | 44 | 156 | 49.9 min | 133.2 s | 22.5× |
| L14 Classification and statistical sins | 6,032 | 3.85% | 58 | 82 | 92 | 49.4 min | 153.1 s | 19.4× |
| L15 Statistical sins and wrap-up | 5,499 | 3.93% | 49 | 91 | 76 | 44.7 min | 199.0 s | 13.5× |
| **All five** | **33,211** | **3.54%** | 378 | 354 | 445 | 246.2 min | 798.0 s | **18.5×** |

Sources: [`wer_by_lecture.csv`](reports/wer_by_lecture.csv) and [`runtime.csv`](reports/runtime.csv).

### Frame classifier: every held-out frame

Rows are the true class, columns the prediction. Each fold trains on four lectures and tests on the fifth, so near-duplicate frames from one lecture never appear in both training and test.

| true \ predicted | slide | code | speaker | other | recall |
|---|---:|---:|---:|---:|---:|
| **slide** (88) | **88** | 0 | 0 | 0 | 100% |
| **code** (15) | 1 | **14** | 0 | 0 | 93.3% |
| **speaker** (200) | 0 | 0 | **200** | 0 | 100% |
| **other** (24) | 0 | 0 | 0 | **24** | 100% |

One mistake in 327 frames: a code demo read as a slide. By held-out lecture, accuracy is 100% for L11, L13, L14 and L15, and 98.5% for L12 (66 frames).

### Slide OCR, lecture by lecture

| Lecture | PDF pages | Readable pages | OCR'd slides | Matched to a page | Title exact | Title characters | Body word recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| L11 | 56 | 1 | 42 | 0 | n/a | n/a | n/a |
| L12 | 36 | 18 | 29 | 16 | 100% | 100% | 85.2% |
| L13 | 34 | 24 | 31 | 23 | 100% | 100% | 84.3% |
| L14 | 23 | 16 | 26 | 15 | 80% | 98.8% | 43.8% |
| L15 | 20 | 15 | 21 | 10 | 90% | 99.7% | 77.5% |

L11's PDF has no usable text layer, so it can't be scored. L14's body recall is low because many of its slides were captured mid-reveal, before every bullet was on screen.

### What the cleaning removed

| OCR check | Rows before | Share | After |
|---|---:|---:|---:|
| Repeated line within a slide (mostly table cells) | 920 | 20.8% | 0 |
| Slide footer or page number | 740 | 16.7% | 0 |
| Fragment under 2 characters | 437 | 9.9% | 0 |
| Low confidence (score < 0.75) | 293 | 6.6% | 0 |
| Extra whitespace, empty, `0` for `o` | 64 | 1.4% | 0 |
| **Rows with any issue** | **1,805** | **40.8%** | **0** |

## What the data shows

- **Lecture 11 ran 1.5 times faster.** It had a different lecturer and averaged **187 words per minute**. Lectures 12 to 15 ran at 119 to 125.
- **The screen shows the lecturer 64% of the time.** Slides fill **31%**, and live code demos **3.6%**.
- **Pace follows the topic.** Lecturers speak 20 to 30 words a minute faster than their own average on ML fundamentals and distance metrics, and slower on logistic regression and statistical sins.
- **The topic timeline matches the syllabus.** Lecture 14 moves from classification to statistical sins at about minute 25, and lecture 15 starts wrapping up the course at about minute 29.

## The project page

A static site on GitHub Pages: **https://iamnikhil-adev.github.io/LectureWise/**. It is plain HTML, CSS and a little JavaScript, with no framework and no build step.

| | |
|---|---|
| ![Five lectures side by side: per-minute bars coloured by what is on screen](docs/screenshots/site-lectures.jpg) | ![Pipeline stages with their measured scores](docs/screenshots/site-pipeline.jpg) |
| **Every lecture, minute by minute.** Hover a bar to read that minute's topic, pace and screen. | **Each stage with its score**, measured against something the course published. |
| ![The Power BI report embedded with page tabs](docs/screenshots/site-dashboard.jpg) | ![4,423 lines in, 2,647 out](docs/screenshots/site-cleaning.jpg) |
| **The dashboard**, all five pages in tabs. | **The cleaning, in one line.** The digits roll into place on scroll. |
| ![The same page in light mode](docs/screenshots/site-light.jpg) | <img src="docs/screenshots/site-mobile.jpg" alt="The page on a phone" width="220"> |
| **Light mode**, one toggle away. | **Phone layout**, no sideways scrolling at 375 px. |

Design notes:
- **Colour:** ink-black paper, ocean blue for slides, cement grey for the speaker, and one flamingo accent for code and actions.
- **Type:** Fraunces for headings, Hanken Grotesk for text.
- **Motion:** the hero strip draws in on load and each lecture rises into place as you scroll (CSS scroll-driven animation). The counters are a plain-JS port of the React Bits CountUp component, sampled from its spring into CSS `linear()` easing. Everything stays still under `prefers-reduced-motion`.
- **Design studies:** three alternative directions are kept in [`site/directions/`](site/directions/).

## Power BI dashboard

Open `powerbi/LectureWise.pbip` in Power BI Desktop (free from the Microsoft Store) and click **Refresh**. The whole report is generated as text by [`powerbi/make_pbip.py`](powerbi/make_pbip.py): 7 tables, 7 relationships, the 8 measures in [`measures.dax`](powerbi/measures.dax), 7 pages and 43 visuals, all on one 16 px grid. See [`powerbi/BUILD.md`](powerbi/BUILD.md).

![Power BI: topic coverage](reports/powerbi_topic_coverage.jpg)

| Page | Shows |
|---|---|
| [Overview](reports/powerbi_overview.jpg) | KPI cards, minutes by topic, speaking rate by lecture |
| [Topic coverage](reports/powerbi_topic_coverage.jpg) | Minutes per topic per lecture, topic share, a minute-by-minute topic timeline |
| [Pace](reports/powerbi_pace.jpg) | Words per minute over time, by part of the lecture, by topic, and the share of screen time showing slides |
| [Slides and transcript](reports/powerbi_slides_transcript.jpg) | Every slide and spoken line, filterable, each linked to that second of the YouTube video |
| [Pipeline quality](reports/powerbi_quality.jpg) | Every metric above, with its scope and how it was measured |
| Minute tooltip (hidden) | Pops up over any minute: its topic, pace and slide share |
| Lecture detail (hidden) | Drill-through: right-click a lecture's bar to open a page filtered to that lecture |

Publishing to the web needs a paid licence, so the report is shared as a [PDF export](reports/LectureWise_dashboard.pdf) and as screenshots.

## How it works

```mermaid
flowchart LR
    SRC[("MIT OCW 6.0002<br/>5 lectures, 4.1 h")]

    subgraph HEAR["Hear"]
        A["Audio"] --> W["faster-whisper large-v3-turbo<br/>RTX 5070, 18.5× real time"]
    end
    subgraph SEE["See"]
        F["2,955 frames<br/>1 every 5 s"] --> C["MobileNetV3 classifier<br/>slide · code · speaker · other"]
    end
    subgraph READ["Read"]
        G["228 slide groups"] --> O["PaddleOCR PP-OCRv5<br/>1 frame per slide, CPU"]
    end

    SRC --> A
    SRC --> F
    C -- "slide frames" --> G

    W -- "4,252 segments" --> CL["clean.py<br/>logged rules, 40.8% → 0% bad rows"]
    O -- "4,423 lines" --> CL
    CL --> M["build_model.py<br/>topics + star schema"]
    M --> PBI["Power BI<br/>5 pages + tooltip + drill-through"]
    M --> WEB["Project page<br/>GitHub Pages"]

    REF[("MIT human transcripts<br/>+ slide PDFs")] --> EV["evaluate.py"]
    W -. "WER 3.54%" .-> EV
    C -. "99.7% accuracy" .-> EV
    O -. "titles 99.7% chars" .-> EV
    EV --> MET["reports/metrics.csv"]
    MET --> PBI

    classDef ref fill:#15161C,stroke:#AEADA6,color:#E9E8E2
    classDef out fill:#F78D9B,stroke:#F78D9B,color:#0B0C10
    class SRC,REF ref
    class PBI,WEB out
```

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

Run them in order from the project folder, for example `.\.venv\Scripts\python.exe src\clean.py`. Steps 1 to 3, 5 and 6 skip work that is already done.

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
- faster-whisper needs `av` 14.x. PyAV 15 and later break its audio decoding.
- PaddleOCR runs on the **CPU build** of PaddlePaddle. Its GPU builds for RTX 50-series on Windows are dev-only and need Python 3.12 or older. Only one frame per unique slide is OCR'd, so the CPU is fast enough.
- Install only `opencv-contrib-python`. PaddleOCR depends on it, and adding `opencv-python` as well makes the two overwrite each other's `cv2` files.

## Limits

- **Frame labels.** One person labelled the 327 training frames by reviewing contact sheets. Spot-check them in `data/interim/label_sheets/` against `data/labels/frame_labels.csv` before quoting the classifier figures. The `code` class has only 15 examples.
- **OCR reference.** Only 44% of the PDF pages have extractable text, and lecture 11's PDF uses fonts without a character map, so OCR accuracy is measured on lectures 12 to 15. Words inside images (tables, charts) are not in the PDF's text layer, so the score is recall of the text layer.
- **Topics.** Topics come from keyword rules over speech and slide text. Keywords matched 224 of the 248 minutes; the other 24 kept the previous minute's topic. Topic accuracy has not been checked against a hand-labelled timeline.
- **WER reference.** WER is computed on lower-cased text with punctuation removed. Numbers are not normalised ("two" vs "2"), which slightly inflates the error.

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
| `index.html`, `site/` | The project page |
| `docs/screenshots/` | Screenshots of the project page used in this README |
| `tests/` | Environment check and logic tests |

## Resume bullets

Every figure below comes from `reports/metrics.csv`.

- Built an end-to-end lecture analytics pipeline (OpenCV, PyTorch, faster-whisper, PaddleOCR, pandas, Power BI) that turns 4.1 hours of lecture video into a minute-level star schema with 8 DAX measures and slide-level drill-through.
- Fine-tuned a MobileNetV3 frame classifier (slide / code / speaker / other) on a laptop GPU. It reached 99.7% accuracy and 0.99 macro F1 under leave-one-lecture-out cross-validation, which prevents leakage from near-duplicate frames.
- Transcribed lectures at 18.5× real time on an RTX 5070 with a 3.54% word error rate against human transcripts (33K words).
- Cleaned the OCR and transcript data with logged, step-by-step rules: rows with quality issues fell from 40.8% to 0%. OCR'd slide titles matched the source PDFs with 99.7% character accuracy.

## Licence and credits

- **Code:** [MIT](LICENSE).
- **Lecture content and derived data:** lecture content © MIT, from MIT OpenCourseWare 6.0002 (Fall 2016), by Prof. Eric Grimson, Prof. John Guttag and Dr. Ana Bell, used under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (see [LICENSE-DATA](LICENSE-DATA)). The derived data, reports and screenshots are shared under the same licence: non-commercial use, with attribution. Videos are not redistributed.
- **Third-party pieces:** the rolling counter is adapted from [React Bits](https://reactbits.dev) CountUp (MIT). Fonts: Fraunces and Hanken Grotesk (SIL Open Font License).
