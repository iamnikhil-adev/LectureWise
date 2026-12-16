"""Fast checks for the cleaning, topic and evaluation logic (no GPU, no data files).
Run: .venv\\Scripts\\python.exe tests\\test_pipeline.py
"""
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from build_model import best_topic, topic_scores  # noqa: E402
from clean import TERMS, strip_boilerplate  # noqa: E402
from evaluate import norm_words, srt_text  # noqa: E402


def test_strip_boilerplate():
    df = pd.DataFrame({
        "lecture_no": 11, "start_sec": [0, 3, 30, 600, 1190],
        "end_sec": [3, 6, 35, 605, 1200],
        "text": ["The following content is provided under a Creative", "Commons license.",
                 "Today we cover clustering.", "k-means picks centroids.", "visit MIT OpenCourseWare at ocw.mit.edu"],
    })
    assert strip_boilerplate(df)["text"].tolist() == ["Today we cover clustering.", "k-means picks centroids."]


def test_term_normalisation():
    text = "we use K means and a knn classifier, Professor Goodtag said"
    for pattern, canonical in TERMS:
        text = pattern.sub(canonical, text)
    assert text == "we use k-means and a KNN classifier, Professor Guttag said"


def test_topic_scores():
    assert best_topic(topic_scores("the centroid of each cluster in k-means")) == "Clustering"
    assert best_topic(topic_scores("nothing relevant here")) is None
    assert best_topic(topic_scores("sensitivity and specificity of the ROC curve")) == "Model evaluation"


def test_srt_text_drops_cue_numbers_and_times():
    srt = "1\n00:00:00,000 --> 00:00:00,790\n\n\n2\n00:00:00,790 --> 00:00:03,130\nGUTTAG: Hello [LAUGHTER]\nworld\n"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.srt"
        p.write_text(srt, encoding="utf-8")
        assert norm_words(srt_text(p)) == "hello world"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("ALL TESTS PASSED")
