"""Generate the LectureWise Power BI project (PBIP: TMDL semantic model + PBIR report) from the CSVs.

Reads  data/processed/*.csv, reports/metrics.csv (headers and types), powerbi/measures.dax
Writes powerbi/LectureWise.pbip, powerbi/LectureWise.SemanticModel/, powerbi/LectureWise.Report/
Open LectureWise.pbip in Power BI Desktop, then Refresh. Run: .venv\\Scripts\\python.exe powerbi\\make_pbip.py
"""
import json
import re
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi"
SM = OUT / "LectureWise.SemanticModel"
RP = OUT / "LectureWise.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"

TABLES = {  # table: csv path relative to the project folder
    "fact_minute": "data/processed/fact_minute.csv",
    "dim_lecture": "data/processed/dim_lecture.csv",
    "dim_topic": "data/processed/dim_topic.csv",
    "dim_minute": "data/processed/dim_minute.csv",
    "slides": "data/processed/slides.csv",
    "segments": "data/processed/segments.csv",
    "metrics": "reports/metrics.csv",
}
RELATIONSHIPS = [  # (many table, column, one table, column)
    ("fact_minute", "lecture_no", "dim_lecture", "lecture_no"),
    ("fact_minute", "topic_key", "dim_topic", "topic_key"),
    ("fact_minute", "minute_index", "dim_minute", "minute_index"),
    ("slides", "lecture_no", "dim_lecture", "lecture_no"),
    ("slides", "topic_key", "dim_topic", "topic_key"),
    ("segments", "lecture_no", "dim_lecture", "lecture_no"),
    ("segments", "topic_key", "dim_topic", "topic_key"),
]
HIDDEN_KEYS = {(t, c) for t, c, _, _ in RELATIONSHIPS}
URL_COLUMNS = {"video_link", "youtube_url"}


def q(name: str) -> str:
    """Quote a TMDL object name when it isn't a plain identifier."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def read_measures() -> list[tuple[str, str]]:
    text = (OUT / "measures.dax").read_text(encoding="utf-8")
    text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("//"))
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        name, expr = block.split("=", 1)
        out.append((name.strip(), " ".join(expr.split())))
    return out


def column_types(csv: Path) -> dict[str, tuple[str, str]]:
    """column -> (TMDL dataType, Power Query type)."""
    df = pd.read_csv(csv, nrows=2000)
    types = {}
    for col, dt in df.dtypes.items():
        if pd.api.types.is_bool_dtype(dt):
            types[col] = ("boolean", "type logical")
        elif pd.api.types.is_integer_dtype(dt):
            types[col] = ("int64", "Int64.Type")
        elif pd.api.types.is_float_dtype(dt):
            types[col] = ("double", "type number")
        else:
            types[col] = ("string", "type text")
    return types


def table_tmdl(name: str, rel_path: str, types: dict, measures: list) -> str:
    lines = [f"table {name}", ""]
    for m_name, expr in measures:
        fmt = "0.0%" if "%" in m_name else "#,0.0" if "per" in m_name else "#,0"
        lines += [f"\tmeasure {q(m_name)} = {expr}", f"\t\tformatString: {fmt}", ""]
    for col, (dtype, _) in types.items():
        lines += [f"\tcolumn {q(col)}", f"\t\tdataType: {dtype}"]
        if (name, col) in HIDDEN_KEYS:
            lines += ["\t\tisHidden"]
        if col in URL_COLUMNS:
            lines += ["\t\tdataCategory: WebUrl"]
        if name == "dim_topic" and col == "topic":
            lines += ["\t\tsortByColumn: topic_order"]
        lines += ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {col}", ""]
    typed = ", ".join(f'{{"{c}", {pq}}}' for c, (_, pq) in types.items())
    file = "\\" + rel_path.replace("/", "\\")  # M strings treat backslash literally
    lines += [
        f"\tpartition {name} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Source = Csv.Document(File.Contents(ProjectFolder & "{file}"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
        "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
        f'\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-US")',
        "\t\t\t\tin",
        "\t\t\t\t    Typed",
        "",
    ]
    return "\n".join(lines)


def write(path: Path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, indent=2)
    path.write_text(text, encoding="utf-8")


def build_model() -> dict:
    measures = read_measures()
    all_types = {}
    for name, rel in TABLES.items():
        all_types[name] = column_types(ROOT / rel)
        write(SM / "definition" / "tables" / f"{name}.tmdl",
              table_tmdl(name, rel, all_types[name], measures if name == "fact_minute" else []))
    write(SM / "definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
                                     "version": "4.2", "settings": {}})
    write(SM / "definition" / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    write(SM / "definition" / "model.tmdl",
          "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n\n"
          + "".join(f"ref table {t}\n" for t in TABLES) + "\nref cultureInfo en-US\n")
    project = str(ROOT).replace('"', '""')
    write(SM / "definition" / "expressions.tmdl",
          f'expression ProjectFolder = "{project}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n')
    write(SM / "definition" / "relationships.tmdl", "\n".join(
        f"relationship rel_{m}_{mc}_{o}\n\tfromColumn: {m}.{mc}\n\ttoColumn: {o}.{oc}\n" for m, mc, o, oc in RELATIONSHIPS))
    write(SM / "definition" / "cultures" / "en-US.tmdl", "cultureInfo en-US\n")
    for t, c, _, _ in RELATIONSHIPS:
        assert c in all_types[t], f"{t}.{c} missing"
    return {name: [m for m, _ in measures] for name in ["fact_minute"]}


# ---------- report ----------

def col(table: str, column: str) -> dict:
    return {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}},
            "queryRef": f"{table}.{column}", "nativeQueryRef": column}


def meas(name: str) -> dict:
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "fact_minute"}}, "Property": name}},
            "queryRef": f"fact_minute.{name}", "nativeQueryRef": name}


def lit(v) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def visual(vid: str, vtype: str, x, y, w, h, roles: dict | None = None, title: str | None = None, objects=None) -> dict:
    v = {"visualType": vtype, "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    if objects:
        v["objects"] = objects
    if title:
        v["visualContainerObjects"] = {"title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'")}}]}
    return {"$schema": f"{SCHEMA}/item/report/definition/visualContainer/2.4.0/schema.json",
            "name": vid, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h, "tabOrder": 0}, "visual": v}


def textbox(vid: str, text: str, x, y, w, h, size="20pt") -> dict:
    v = visual(vid, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": text, "textStyle": {"fontSize": size, "fontWeight": "600"}}]}]}}]})
    return v


LEC = col("dim_lecture", "lecture_label")
TOPIC = col("dim_topic", "topic")
MIN = col("dim_minute", "minute_index")

PAGES = {
    "overview": ("Overview", [
        textbox("title", "LectureWise: MIT 6.0002 lectures 11-15 (4.1 h)", 20, 10, 900, 50),
        visual("lecture_slicer", "slicer", 960, 10, 300, 170, {"Values": [LEC]}, "Lecture"),
        visual("card_minutes", "card", 20, 70, 180, 110, {"Values": [meas("Lecture Minutes")]}),
        visual("card_words", "card", 205, 70, 180, 110, {"Values": [meas("Words Spoken")]}),
        visual("card_wpm", "card", 390, 70, 180, 110, {"Values": [meas("Speaking Rate (wpm)")]}),
        visual("card_slides", "card", 575, 70, 180, 110, {"Values": [meas("Slides per 10 Min")]}),
        visual("card_code", "card", 760, 70, 180, 110, {"Values": [meas("Code Demo Minutes")]}),
        visual("metrics_table", "tableEx", 20, 200, 700, 500,
               {"Values": [col("metrics", "metric"), col("metrics", "value"), col("metrics", "unit"), col("metrics", "scope")]},
               "Pipeline quality (measured against human references)"),
        visual("screen_share", "donutChart", 740, 200, 520, 500,
               {"Category": [TOPIC], "Y": [meas("Lecture Minutes")]}, "Minutes by topic"),
    ]),
    "topics": ("Topic coverage", [
        visual("topic_by_lecture", "barChart", 20, 20, 620, 330,
               {"Category": [LEC], "Series": [TOPIC], "Y": [meas("Lecture Minutes")]}, "Minutes per topic in each lecture"),
        visual("topic_share", "clusteredBarChart", 660, 20, 600, 330,
               {"Category": [TOPIC], "Y": [meas("Topic Share %")]}, "Share of lecture time by topic"),
        visual("timeline", "columnChart", 20, 370, 1240, 330,
               {"Category": [MIN], "Series": [TOPIC], "Y": [meas("Lecture Minutes")]},
               "Topic timeline: minutes of lecture (filter with the lecture slicer)"),
        visual("lecture_slicer2", "slicer", 1100, 375, 150, 120, {"Values": [col("dim_lecture", "lecture_no")]}),
    ]),
    "pace": ("Pace", [
        visual("pace_line", "lineChart", 20, 20, 820, 330,
               {"Category": [MIN], "Series": [LEC], "Y": [meas("Speaking Rate (wpm)")]}, "Speaking rate by minute (words per minute)"),
        visual("pace_part", "clusteredColumnChart", 860, 20, 400, 330,
               {"Category": [col("fact_minute", "lecture_part")], "Y": [meas("Speaking Rate (wpm)")]}, "Pace at start, middle, end"),
        visual("pace_topic", "clusteredBarChart", 20, 370, 600, 330,
               {"Category": [TOPIC], "Y": [meas("Pace vs Lecture Avg (wpm)")]}, "Pace vs the lecture's own average, by topic"),
        visual("slide_share", "lineChart", 640, 370, 620, 330,
               {"Category": [MIN], "Y": [meas("Slide Screen Share %")]}, "Share of screen time showing slides, by minute"),
    ]),
    "slides": ("Slides and transcript", [
        visual("topic_slicer", "slicer", 20, 20, 300, 300, {"Values": [TOPIC]}, "Topic"),
        visual("lecture_slicer3", "slicer", 20, 340, 300, 200, {"Values": [LEC]}, "Lecture"),
        visual("slides_table", "tableEx", 340, 20, 920, 330,
               {"Values": [col("slides", "start_label"), col("slides", "title"), col("slides", "words"),
                           col("slides", "on_screen_sec"), col("slides", "video_link")]}, "Slides (link opens the video at that second)"),
        visual("segments_table", "tableEx", 340, 370, 920, 330,
               {"Values": [col("segments", "start_label"), col("segments", "text"), col("segments", "video_link")]},
               "What was said"),
    ]),
}


def build_report() -> None:
    theme = "LectureWiseBase"
    write(RP / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
                                   "version": "4.0", "datasetReference": {"byPath": {"path": "../LectureWise.SemanticModel"}}})
    write(RP / "definition" / "version.json",
          {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write(RP / "StaticResources" / "SharedResources" / "BaseThemes" / f"{theme}.json",
          {"name": theme, "dataColors": ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f",
                                         "#edc948", "#b07aa1", "#9c755f", "#bab0ac"]})
    write(RP / "definition" / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/3.0.0/schema.json",
        "themeCollection": {"baseTheme": {"name": theme, "type": "SharedResources",
                                          "reportVersionAtImport": {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"}}},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": theme, "path": f"BaseThemes/{theme}.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True},
    })
    write(RP / "definition" / "pages" / "pages.json",
          {"$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
           "pageOrder": list(PAGES), "activePageName": "overview"})
    for pid, (display, visuals) in PAGES.items():
        write(RP / "definition" / "pages" / pid / "page.json",
              {"$schema": f"{SCHEMA}/item/report/definition/page/2.0.0/schema.json", "name": pid,
               "displayName": display, "displayOption": "FitToPage", "width": 1280, "height": 720})
        for v in visuals:
            write(RP / "definition" / "pages" / pid / "visuals" / v["name"] / "visual.json", v)


def check_fields(measure_names: dict) -> None:
    """Every field a visual uses must exist in the model."""
    cols = {t: set(pd.read_csv(ROOT / p, nrows=0).columns) for t, p in TABLES.items()}
    for _, visuals in PAGES.values():
        for v in visuals:
            for role in v["visual"].get("query", {}).get("queryState", {}).values():
                for p in role["projections"]:
                    f = p["field"]
                    if "Column" in f:
                        t, c = f["Column"]["Expression"]["SourceRef"]["Entity"], f["Column"]["Property"]
                        assert c in cols[t], f"{v['name']}: {t}.{c} not in model"
                    else:
                        assert f["Measure"]["Property"] in measure_names["fact_minute"], f"{v['name']}: unknown measure"


def main() -> None:
    for d in (SM, RP):
        if d.exists():
            shutil.rmtree(d)  # generated output only; regenerated in full below
    measure_names = build_model()
    build_report()
    check_fields(measure_names)
    write(OUT / "LectureWise.pbip", {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                    "artifacts": [{"report": {"path": "LectureWise.Report"}}],
                                    "settings": {"enableAutoRecovery": True}})
    n = sum(len(v) for _, v in PAGES.values())
    print(f"wrote {OUT / 'LectureWise.pbip'}: {len(TABLES)} tables, {len(RELATIONSHIPS)} relationships, "
          f"{len(measure_names['fact_minute'])} measures, {len(PAGES)} pages, {n} visuals")


if __name__ == "__main__":
    main()
