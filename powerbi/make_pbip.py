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


def first(table: str, column: str) -> dict:
    """A text column a card can show: Min (function 3) of it, which is the value when one row is in context."""
    c = col(table, column)
    return {"field": {"Aggregation": {"Expression": c["field"], "Function": 3}},
            "queryRef": f"Min({table}.{column})", "nativeQueryRef": f"First {column}"}


def meas(name: str) -> dict:
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "fact_minute"}}, "Property": name}},
            "queryRef": f"fact_minute.{name}", "nativeQueryRef": name}


def lit(v) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def visual(vid: str, vtype: str, x, y, w, h, roles: dict | None = None, title: str | None = None, objects=None) -> dict:
    v = {"visualType": vtype, "drillFilterOtherVisuals": True}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
    objects = dict(objects or {})
    container = {"visualTooltip": objects.pop("visualTooltip")} if "visualTooltip" in objects else {}
    if objects:
        v["objects"] = objects
    if title:
        container["title"] = [{"properties": {"show": lit("true"), "text": lit(f"'{title}'")}}]
    if container:
        v["visualContainerObjects"] = container
    return {"$schema": f"{SCHEMA}/item/report/definition/visualContainer/2.4.0/schema.json",
            "name": vid, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h, "tabOrder": 0}, "visual": v}


def textbox(vid: str, text: str, x, y, w, h, size="20pt", sub: str | None = None) -> dict:
    runs = [{"value": text, "textStyle": {"fontSize": size, "fontFamily": "Georgia", "color": INK}}]
    if sub:
        runs.append({"value": "   " + sub, "textStyle": {"fontSize": "11pt", "color": MUTED}})
    return visual(vid, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": [{"textRuns": runs}]}}]})


# Palette, from the project site (site/site.css, converted from OKLCH)
PAPER, PAPER2, RULE, INK, MUTED = "#08120D", "#101B15", "#2D3932", "#E9E8E2", "#AEAFA6"
FLAMINGO = "#F78D9B"
# topic order: fundamentals, distance, clustering, kNN, logistic, evaluation, statistical sins (the odd one), wrap-up, unassigned
DATA_COLORS = ["#5AA2C6", "#67ACAC", "#5C8E67", "#D3BB8A", "#C18063", "#AA9DC5", FLAMINGO, "#AABF9F", "#6F7D84"]


def solid(c: str) -> dict:
    return {"solid": {"color": c}}


THEME = {
    "name": "LectureWiseField",
    "dataColors": DATA_COLORS,
    "background": PAPER, "foreground": INK, "tableAccent": FLAMINGO,
    "good": "#5C8E67", "neutral": "#D3BB8A", "bad": FLAMINGO,
    "textClasses": {
        "callout": {"fontFace": "Georgia", "fontSize": 30, "color": INK},
        "title": {"fontFace": "Segoe UI", "fontSize": 12, "color": INK},
        "header": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": INK},
        "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": MUTED},
    },
    "visualStyles": {
        "*": {"*": {
            "background": [{"show": True, "color": solid(PAPER2), "transparency": 0}],
            "border": [{"show": True, "color": solid(RULE), "radius": 10}],
            "dropShadow": [{"show": False}],
            "title": [{"fontColor": solid(INK), "fontFamily": "Georgia", "fontSize": 13}],
            "categoryAxis": [{"labelColor": solid(MUTED), "titleColor": solid(MUTED), "gridlineShow": False}],
            "valueAxis": [{"labelColor": solid(MUTED), "titleColor": solid(MUTED), "gridlineColor": solid(RULE)}],
            "legend": [{"labelColor": solid(MUTED)}],
            "labels": [{"color": solid(INK)}],
            "visualHeader": [{"foreground": solid(MUTED), "background": solid(PAPER2), "border": solid(PAPER2)}],
        }},
        "page": {"*": {"background": [{"color": solid(PAPER), "transparency": 0}],
                       "outspace": [{"color": solid(PAPER), "transparency": 0}]}},
        "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}]}},
        "pageNavigator": {"*": {"background": [{"show": False}], "border": [{"show": False}]}},
        "actionButton": {"*": {"background": [{"show": False}], "border": [{"show": False}]}},
        "card": {"*": {"labels": [{"color": solid(INK), "fontFamily": "Georgia"}],
                       "categoryLabels": [{"color": solid(MUTED)}]}},
        "tableEx": {"*": {"grid": [{"gridHorizontalColor": solid(RULE), "gridVerticalShow": False, "rowPadding": 6}],
                          "columnHeaders": [{"fontColor": solid(MUTED), "backColor": solid(PAPER2)}],
                          "values": [{"fontColorPrimary": solid(INK), "backColorPrimary": solid(PAPER2),
                                      "fontColorSecondary": solid(INK), "backColorSecondary": solid(PAPER2)}]}},
        "slicer": {"*": {"items": [{"fontColor": solid(INK), "background": solid(PAPER2)}],
                         "header": [{"fontColor": solid(MUTED)}]}},
    },
}

# Grid: 1280 x 720 canvas, 24 px margins, 16 px gutters, 72 px header band, content from y 88 to y 696.
M, G, CW, TOP, BOTTOM = 24, 16, 1232, 88, 696


def cell(n: int, i: int, span: int = 1) -> tuple[float, float]:
    """x and width of column i (spanning `span`) in an n-column grid."""
    w = (CW - (n - 1) * G) / n
    return round(M + i * (w + G), 1), round(span * w + (span - 1) * G, 1)


def rows(n: int) -> list[tuple[float, float]]:
    """y and height of n equal rows filling the content area."""
    h = (BOTTOM - TOP - (n - 1) * G) / n
    return [(round(TOP + i * (h + G), 1), round(h, 1)) for i in range(n)]


def at(vid, vtype, n, i, y, h, span=1, roles=None, title=None, objects=None) -> dict:
    """A visual placed on the column grid."""
    x, w = cell(n, i, span)
    return visual(vid, vtype, x, y, w, h, roles, title, objects)


def header(page_title: str, sub: str) -> list[dict]:
    return [textbox("hdr_title", page_title, M, 14, 600, 56, sub=sub),
            visual("hdr_nav", "pageNavigator", 624, 22, 632, 44, objects=NAV)]


TIP = {"visualTooltip": [{"properties": {"show": lit("true"), "section": lit("'minute_tip'")}}]}


def state(sel: str, fill: str, text: str) -> list[dict]:
    """Navigator button colours for one state (default, hover, selected)."""
    color = lambda c: {"solid": {"color": lit(f"'{c}'")}}
    return [{"properties": {"fillColor": color(fill), "transparency": lit("0D")}, "selector": {"id": sel}},
            {"properties": {"fontColor": color(text)}, "selector": {"id": sel}}]


_NAV_STATES = [state("default", PAPER2, MUTED), state("hover", "#16231C", INK), state("selected", INK, PAPER)]
NAV = {"pages": [{"properties": {"showHiddenPages": lit("false")}}],
       "fill": [s[0] for s in _NAV_STATES], "text": [s[1] for s in _NAV_STATES]}

LEC = col("dim_lecture", "lecture_label")
TOPIC = col("dim_topic", "topic")
MIN = col("dim_minute", "minute_index")
NAMECARD = {"categoryLabels": [{"properties": {"show": lit("false")}}],
            "labels": [{"properties": {"fontSize": lit("16D")}}]}
CARDS = ["Lecture Minutes", "Words Spoken", "Speaking Rate (wpm)", "Slides per 10 Min", "Code Demo Minutes"]


def card_row(prefix: str) -> list[dict]:
    return [at(f"{prefix}_{i}", "card", 5, i, TOP, 104, roles={"Values": [meas(m)]}) for i, m in enumerate(CARDS)]


(Y1, H1), (Y2, H2) = rows(2)
PAGES = {  # page id: (display name, visuals, extra page.json properties)
    "overview": ("Overview", header("Overview", "MIT 6.0002, lectures 11 to 15, 4.1 hours") + card_row("card") + [
        at("topic_donut", "donutChart", 2, 0, 208, 488, roles={"Category": [TOPIC], "Y": [meas("Lecture Minutes")]},
           title="Minutes by topic"),
        at("pace_by_lecture", "clusteredColumnChart", 2, 1, 208, 488,
           roles={"Category": [LEC], "Y": [meas("Speaking Rate (wpm)")]},
           title="Speaking rate by lecture (right-click a bar for lecture detail)"),
    ], {}),
    "topics": ("Topic coverage", header("Topic coverage", "keyword rules over speech and slide text") + [
        at("topic_by_lecture", "barChart", 2, 0, TOP, 288,
           roles={"Category": [LEC], "Series": [TOPIC], "Y": [meas("Lecture Minutes")]}, title="Minutes per topic in each lecture"),
        at("topic_share", "clusteredBarChart", 2, 1, TOP, 288,
           roles={"Category": [TOPIC], "Y": [meas("Topic Share %")]}, title="Share of lecture time by topic"),
        at("timeline", "columnChart", 4, 0, 392, 304, span=3,
           roles={"Category": [MIN], "Series": [TOPIC], "Y": [meas("Lecture Minutes")]},
           title="Topic timeline, one column per lecture minute (hover for detail)", objects=TIP),
        at("lecture_slicer", "slicer", 4, 3, 392, 304, roles={"Values": [LEC]}, title="Lecture"),
    ], {}),
    "pace": ("Pace", header("Pace", "words per minute, from speech time only") + [
        at("pace_line", "lineChart", 2, 0, Y1, H1, roles={"Category": [MIN], "Series": [LEC], "Y": [meas("Speaking Rate (wpm)")]},
           title="Speaking rate by minute (hover for detail)", objects=TIP),
        at("pace_part", "clusteredColumnChart", 2, 1, Y1, H1,
           roles={"Category": [col("fact_minute", "lecture_part")], "Y": [meas("Speaking Rate (wpm)")]},
           title="Pace at start, middle, end"),
        at("pace_topic", "clusteredBarChart", 2, 0, Y2, H2,
           roles={"Category": [TOPIC], "Y": [meas("Pace vs Lecture Avg (wpm)")]}, title="Pace against the lecture's own average, by topic"),
        at("slide_share", "lineChart", 2, 1, Y2, H2,
           roles={"Category": [MIN], "Y": [meas("Slide Screen Share %")]}, title="Share of screen time showing slides, by minute"),
    ], {}),
    "slides": ("Slides and transcript", header("Slides and transcript", "links open the video at that second") + [
        at("topic_slicer", "slicer", 4, 0, Y1, H1, roles={"Values": [TOPIC]}, title="Topic"),
        at("lecture_slicer3", "slicer", 4, 0, Y2, H2, roles={"Values": [LEC]}, title="Lecture"),
        at("slides_table", "tableEx", 4, 1, Y1, H1, span=3,
           roles={"Values": [col("slides", "start_label"), col("slides", "title"), col("slides", "words"),
                             col("slides", "on_screen_sec"), col("slides", "video_link")]}, title="Slides"),
        at("segments_table", "tableEx", 4, 1, Y2, H2, span=3,
           roles={"Values": [col("segments", "start_label"), col("segments", "text"), col("segments", "video_link")]},
           title="What was said"),
    ], {}),
    "quality": ("Pipeline quality", header("Pipeline quality", "each stage scored against a human reference") + [
        visual("metrics_table", "tableEx", M, TOP, CW, BOTTOM - TOP,
               {"Values": [col("metrics", "metric"), col("metrics", "value"), col("metrics", "unit"),
                           col("metrics", "scope"), col("metrics", "how_measured")]}),
    ], {}),
    # pop-up pages: a tooltip over the minute charts, and a drill-through from any lecture
    "minute_tip": ("Minute tooltip", [
        visual("tip_topic", "card", 8, 8, 384, 80, {"Values": [first("dim_topic", "topic")]}, objects=NAMECARD),
        visual("tip_wpm", "card", 8, 96, 188, 96, {"Values": [meas("Speaking Rate (wpm)")]}),
        visual("tip_slide", "card", 204, 96, 188, 96, {"Values": [meas("Slide Screen Share %")]}),
    ], {"type": "Tooltip", "visibility": "HiddenInViewMode", "width": 400, "height": 200, "displayOption": "ActualSize",
        "pageBinding": {"name": "pb_minute_tip", "type": "Tooltip"}}),
    "lecture_detail": ("Lecture detail", [
        visual("back", "actionButton", M, 22, 44, 44, objects={
            "icon": [{"properties": {"shapeType": lit("'back'"), "lineColor": {"solid": {"color": lit(f"'{INK}'")}}},
                      "selector": {"id": "default"}}],
            "visualLink": [{"properties": {"show": lit("true"), "type": lit("'Back'")}}]}),
        textbox("hdr_title", "Lecture detail", 80, 14, 600, 56, sub="reached by drill-through from any lecture"),
        visual("dt_which", "card", 824, 14, 432, 64, {"Values": [first("dim_lecture", "lecture_label")]}, objects=NAMECARD),
    ] + card_row("dcard") + [
        visual("detail_pace", "lineChart", M, 208, CW, 236,
               {"Category": [MIN], "Y": [meas("Speaking Rate (wpm)")]}, "Speaking rate by minute", TIP),
        visual("detail_topics", "columnChart", M, 460, CW, 236,
               {"Category": [MIN], "Series": [TOPIC], "Y": [meas("Lecture Minutes")]}, "Topic by minute", TIP),
    ], {"type": "Drillthrough", "visibility": "HiddenInViewMode",
        "filterConfig": {"filters": [{"name": "dt_lecture", "field": LEC["field"], "type": "Categorical",
                                      "howCreated": "Drillthrough"}]},
        "pageBinding": {"name": "pb_lecture", "type": "Drillthrough",
                        "parameters": [{"name": "pp_lecture", "boundFilter": "dt_lecture", "fieldExpr": LEC["field"]}]}}),
}


def build_report() -> None:
    theme = THEME["name"]
    write(RP / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
                                   "version": "4.0", "datasetReference": {"byPath": {"path": "../LectureWise.SemanticModel"}}})
    write(RP / "definition" / "version.json",
          {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write(RP / "StaticResources" / "SharedResources" / "BaseThemes" / f"{theme}.json", THEME)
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
    for pid, (display, visuals, extra) in PAGES.items():
        page = {"$schema": f"{SCHEMA}/item/report/definition/page/2.0.0/schema.json", "name": pid,
                "displayName": display, "displayOption": "FitToPage", "width": 1280, "height": 720}
        write(RP / "definition" / "pages" / pid / "page.json", {**page, **extra})
        names = [v["name"] for v in visuals]
        assert len(names) == len(set(names)), f"duplicate visual name on {pid}"
        w, h = extra.get("width", 1280), extra.get("height", 720)
        for v in visuals:
            p = v["position"]  # every visual stays inside its canvas
            assert p["x"] >= 0 and p["y"] >= 0 and p["x"] + p["width"] <= w + 0.5 and p["y"] + p["height"] <= h + 0.5, \
                f"{pid}/{v['name']} off canvas"
            write(RP / "definition" / "pages" / pid / "visuals" / v["name"] / "visual.json", v)


def check_fields(measure_names: dict) -> None:
    """Every field a visual uses must exist in the model."""
    cols = {t: set(pd.read_csv(ROOT / p, nrows=0).columns) for t, p in TABLES.items()}
    for _, visuals, _ in PAGES.values():
        for v in visuals:
            for role in v["visual"].get("query", {}).get("queryState", {}).values():
                for p in role["projections"]:
                    f = p["field"]
                    f = f["Aggregation"]["Expression"] if "Aggregation" in f else f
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
    n = sum(len(v) for _, v, _ in PAGES.values())
    print(f"wrote {OUT / 'LectureWise.pbip'}: {len(TABLES)} tables, {len(RELATIONSHIPS)} relationships, "
          f"{len(measure_names['fact_minute'])} measures, {len(PAGES)} pages, {n} visuals")


if __name__ == "__main__":
    main()
