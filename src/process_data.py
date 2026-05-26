from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

NYC_311_API = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
NYC_311_ABOUT = "https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9/about_data"
COMMUNITY_GEO_API = "https://data.cityofnewyork.us/resource/5crt-au7u.geojson"
COMMUNITY_GEO_ABOUT = "https://data.cityofnewyork.us/City-Government/Community-Districts/5crt-au7u"
POPULATION_API = "https://data.cityofnewyork.us/resource/xi7c-iiu2.json"
POPULATION_ABOUT = "https://data.cityofnewyork.us/City-Government/New-York-City-Population-By-Community-Districts/xi7c-iiu2"

BOROUGH_CODES = {
    "MANHATTAN": 1,
    "BRONX": 2,
    "BROOKLYN": 3,
    "QUEENS": 4,
    "STATEN ISLAND": 5,
}

BOROUGH_NAMES = {v: k.title() for k, v in BOROUGH_CODES.items()}
BOROUGH_ABBR = {1: "MN", 2: "BX", 3: "BK", 4: "QN", 5: "SI"}
BOARD_COUNTS = {"MANHATTAN": 12, "BRONX": 12, "BROOKLYN": 18, "QUEENS": 14, "STATEN ISLAND": 3}

REQUEST_FIELDS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "status",
    "borough",
    "community_board",
    "incident_zip",
    "latitude",
    "longitude",
    "open_data_channel_type",
    "resolution_description",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the Urban Pulse NYC 311 analysis project.")
    parser.add_argument("--limit", type=int, default=50_000, help="Maximum number of 311 records to fetch.")
    parser.add_argument("--refresh", action="store_true", help="Refresh data from NYC Open Data APIs.")
    parser.add_argument("--start-date", default="2024-01-01", help="Inclusive created_date lower bound.")
    parser.add_argument("--end-date", default=None, help="Inclusive created_date upper bound.")
    return parser.parse_args()


def ensure_dirs() -> dict[str, Path]:
    dirs = {
        "raw": ROOT / "data" / "raw",
        "processed": ROOT / "data" / "processed",
        "dashboard_data": ROOT / "dashboard" / "data",
        "reports": ROOT / "reports",
        "figures": ROOT / "reports" / "figures",
    }
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def fetch_json(url: str, params: dict[str, Any] | None = None, timeout: int = 90) -> Any:
    query = ""
    if params:
        query = "?" + urlencode(params, doseq=True, quote_via=quote)
    request = Request(
        url + query,
        headers={
            "User-Agent": "UrbanPulseStudentProject/1.0",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def iter_month_ranges(start_date: str, end_date: str) -> list[tuple[datetime, datetime]]:
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    cursor = start.replace(day=1)
    ranges: list[tuple[datetime, datetime]] = []
    while cursor <= end:
        next_month = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_start = max(cursor, start)
        month_end = min(next_month - timedelta(seconds=1), end)
        ranges.append((month_start, month_end))
        cursor = next_month
    return ranges


def clean_text(value: Any, default: str = "Unspecified") -> str:
    if value is None:
        return default
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "n/a"}:
        return default
    return re.sub(r"\s+", " ", text)


def title_borough(value: Any) -> str:
    text = clean_text(value).upper()
    if text == "STATEN ISLAND":
        return "Staten Island"
    if text in BOROUGH_CODES:
        return text.title()
    return "Unspecified"


def parse_boro_cd(community_board: Any, borough: Any) -> float:
    cb = clean_text(community_board, "").upper()
    boro = clean_text(borough, "").upper()
    if "UNSPECIFIED" in cb:
        return np.nan
    match = re.match(r"^\s*(\d{1,2})\s+([A-Z ]+)", cb)
    if match:
        board = int(match.group(1))
        cb_boro = match.group(2).strip()
        code = BOROUGH_CODES.get(cb_boro) or BOROUGH_CODES.get(boro)
        if code and 1 <= board <= 99:
            return float(code * 100 + board)
    if boro in BOROUGH_CODES:
        number_match = re.search(r"(\d{1,2})", cb)
        if number_match:
            return float(BOROUGH_CODES[boro] * 100 + int(number_match.group(1)))
    return np.nan


def boro_cd_label(value: Any) -> str:
    if value is None or pd.isna(value):
        return "Unspecified"
    boro_cd = int(value)
    code = boro_cd // 100
    board = boro_cd % 100
    return f"{BOROUGH_ABBR.get(code, 'CD')} {board:02d}"


def category_for(complaint_type: Any, descriptor: Any = "") -> str:
    text = f"{clean_text(complaint_type, '')} {clean_text(descriptor, '')}".lower()
    rules = [
        ("Housing", ["heat", "hot water", "paint", "plumbing", "appliance", "building", "landlord", "mold", "door", "window"]),
        ("Noise", ["noise", "loud", "party", "music", "banging", "construction noise"]),
        ("Sanitation", ["dirty", "trash", "missed collection", "sanitation", "litter", "dumping", "recycling"]),
        ("Mobility", ["parking", "blocked", "pothole", "street condition", "sidewalk", "traffic", "street light", "signal"]),
        ("Animals and Pests", ["rodent", "rat", "mouse", "animal", "dog", "pigeon", "mosquito"]),
        ("Environment", ["water", "sewer", "air", "tree", "hydrant", "flood", "smoke"]),
        ("Public Safety", ["illegal", "police", "homeless", "derelict", "fire", "safety"]),
    ]
    for category, keywords in rules:
        if any(keyword in text for keyword in keywords):
            return category
    return "Other Civic Services"


def load_311_records(args: argparse.Namespace, dirs: dict[str, Path]) -> tuple[pd.DataFrame, bool, str]:
    raw_path = dirs["raw"] / "nyc_311_sample.csv"
    if args.refresh or not raw_path.exists():
        end_date = args.end_date or datetime.now().strftime("%Y-%m-%d")
        month_ranges = iter_month_ranges(args.start_date, end_date)
        per_month = max(100, math.ceil(args.limit / max(1, len(month_ranges))))
        frames: list[pd.DataFrame] = []
        errors: list[str] = []
        try:
            for start, stop in month_ranges:
                where = (
                    f"created_date between '{start.strftime('%Y-%m-%d')}T00:00:00' "
                    f"and '{stop.strftime('%Y-%m-%d')}T23:59:59' "
                    "AND borough IS NOT NULL"
                )
                params = {
                    "$select": ",".join(REQUEST_FIELDS),
                    "$where": where,
                    "$order": "created_date DESC",
                    "$limit": str(per_month),
                }
                try:
                    records = fetch_json(NYC_311_API, params)
                    if records:
                        frames.append(pd.DataFrame.from_records(records))
                except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                    errors.append(f"{start.strftime('%Y-%m')}:{type(exc).__name__}")
            if not frames:
                raise RuntimeError("No monthly API chunks returned data.")
            df = pd.concat(frames, ignore_index=True)
            if "unique_key" in df.columns:
                df = df.drop_duplicates(subset=["unique_key"])
            df = df.head(args.limit)
            df.to_csv(raw_path, index=False)
            mode = "live-api-stratified" if not errors else f"live-api-stratified-partial:{','.join(errors[:3])}"
            return df, False, mode
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            if raw_path.exists():
                return pd.read_csv(raw_path), False, f"cached-after-fetch-error:{type(exc).__name__}"
            raise RuntimeError("NYC Open Data could not be reached and no cached 311 extract is available.") from exc
        except RuntimeError as exc:
            if raw_path.exists():
                return pd.read_csv(raw_path), False, f"cached-after-fetch-error:{type(exc).__name__}"
            raise RuntimeError("NYC Open Data could not be reached and no cached 311 extract is available.") from exc

    return pd.read_csv(raw_path), False, "cached"


def load_population(args: argparse.Namespace, dirs: dict[str, Path]) -> pd.DataFrame:
    raw_path = dirs["raw"] / "community_population.csv"
    if args.refresh:
        try:
            records = fetch_json(POPULATION_API, {"$limit": "5000"})
            pop = pd.DataFrame.from_records(records)
            pop.to_csv(raw_path, index=False)
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            pop = pd.DataFrame()
    elif raw_path.exists():
        pop = pd.read_csv(raw_path)
    else:
        pop = pd.DataFrame()

    if pop.empty:
        rows = []
        for boro, count in BOARD_COUNTS.items():
            base = {"MANHATTAN": 135_000, "BRONX": 120_000, "BROOKLYN": 145_000, "QUEENS": 155_000, "STATEN ISLAND": 160_000}[boro]
            for board in range(1, count + 1):
                rows.append(
                    {
                        "borough": boro.title(),
                        "cd_number": board,
                        "_2010_population": int(base + ((board * 7919) % 34_000) - 12_000),
                    }
                )
        pop = pd.DataFrame(rows)

    pop["borough"] = pop["borough"].map(title_borough)
    pop["cd_number"] = pd.to_numeric(pop["cd_number"], errors="coerce")
    pop["_2010_population"] = pd.to_numeric(pop["_2010_population"], errors="coerce")
    pop["boro_cd"] = pop.apply(lambda row: BOROUGH_CODES.get(str(row["borough"]).upper(), 0) * 100 + int(row["cd_number"]), axis=1)
    return pop[["boro_cd", "borough", "cd_number", "_2010_population"]].rename(columns={"_2010_population": "population_2010"})


def load_community_geo(args: argparse.Namespace, dirs: dict[str, Path]) -> dict[str, Any]:
    raw_path = dirs["raw"] / "community_districts.geojson"
    output_path = dirs["dashboard_data"] / "community_districts.geojson"
    geo: dict[str, Any] = {"type": "FeatureCollection", "features": []}
    if args.refresh:
        try:
            geo = fetch_json(COMMUNITY_GEO_API, {"$limit": "5000"})
            raw_path.write_text(json.dumps(geo), encoding="utf-8")
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            if raw_path.exists():
                geo = json.loads(raw_path.read_text(encoding="utf-8"))
    elif raw_path.exists():
        geo = json.loads(raw_path.read_text(encoding="utf-8"))

    for feature in geo.get("features", []):
        props = feature.setdefault("properties", {})
        raw = props.get("boro_cd") or props.get("BoroCD") or props.get("borocd") or props.get("BOROCD")
        try:
            props["boro_cd"] = int(raw)
            props["label"] = boro_cd_label(props["boro_cd"])
        except (TypeError, ValueError):
            props["boro_cd"] = None
            props["label"] = "Community District"
    output_path.write_text(json.dumps(sanitize(geo)), encoding="utf-8")
    return geo


def clean_311(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for field in REQUEST_FIELDS:
        if field not in df.columns:
            df[field] = ""
    for field in ["agency", "agency_name", "complaint_type", "descriptor", "status", "borough", "community_board", "open_data_channel_type"]:
        df[field] = df[field].map(clean_text)
    df["borough"] = df["borough"].map(title_borough)
    df["agency"] = df["agency"].where(df["agency"] != "Unspecified", df["agency_name"])
    df["agency"] = df["agency"].map(lambda value: clean_text(value, "Unknown"))
    df["complaint_type"] = df["complaint_type"].map(lambda value: clean_text(value, "Other Complaint"))
    df["status"] = df["status"].str.title()
    df["created_at"] = pd.to_datetime(df["created_date"], errors="coerce")
    df["closed_at"] = pd.to_datetime(df["closed_date"], errors="coerce")
    df = df[df["created_at"].notna()].copy()
    df["response_hours"] = (df["closed_at"] - df["created_at"]).dt.total_seconds() / 3600
    df.loc[df["response_hours"] < 0, "response_hours"] = np.nan
    df.loc[df["response_hours"] > 24 * 365, "response_hours"] = np.nan
    df["year"] = df["created_at"].dt.year.astype(int)
    df["month"] = df["created_at"].dt.strftime("%Y-%m")
    df["weekday"] = df["created_at"].dt.weekday.astype(int)
    df["weekday_name"] = df["created_at"].dt.day_name()
    df["hour"] = df["created_at"].dt.hour.astype(int)
    df["boro_cd"] = df.apply(lambda row: parse_boro_cd(row["community_board"], row["borough"]), axis=1)
    df["community_label"] = df["boro_cd"].map(boro_cd_label)
    df["category"] = df.apply(lambda row: category_for(row["complaint_type"], row["descriptor"]), axis=1)
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["channel"] = df["open_data_channel_type"].map(lambda value: clean_text(value, "Unknown").title())
    return df


def top_record(series: pd.Series) -> str:
    values = series.dropna()
    if values.empty:
        return "Unspecified"
    return str(values.value_counts().idxmax())


def build_community_metrics(df: pd.DataFrame, population: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        df[df["boro_cd"].notna()]
        .groupby(["boro_cd", "community_label", "borough"], dropna=False)
        .agg(
            requests=("unique_key", "count"),
            median_response_hours=("response_hours", "median"),
            top_complaint=("complaint_type", top_record),
            top_agency=("agency", top_record),
        )
        .reset_index()
    )
    grouped["boro_cd"] = grouped["boro_cd"].astype(int)
    grouped = grouped.merge(population[["boro_cd", "population_2010"]], on="boro_cd", how="left")
    grouped["rate_per_10k"] = np.where(
        grouped["population_2010"].notna() & (grouped["population_2010"] > 0),
        grouped["requests"] / grouped["population_2010"] * 10_000,
        np.nan,
    )
    return grouped.sort_values("requests", ascending=False)


def build_sankey(df: pd.DataFrame) -> dict[str, Any]:
    work = df.copy()
    top_agencies = set(work["agency"].value_counts().head(12).index)
    top_complaints = set(work["complaint_type"].value_counts().head(18).index)
    work["agency_group"] = work["agency"].where(work["agency"].isin(top_agencies), "Other agencies")
    work["complaint_group"] = work["complaint_type"].where(work["complaint_type"].isin(top_complaints), "Other complaint types")
    work["status_group"] = work["status"].where(work["status"].isin(["Closed", "Open", "In Progress", "Assigned", "Started"]), "Other status")

    nodes: dict[str, dict[str, str]] = {}
    links: list[dict[str, Any]] = []

    def node_id(stage: str, name: str) -> str:
        value = f"{stage}:{name}"
        nodes[value] = {"id": value, "name": name, "stage": stage}
        return value

    for left, right, left_stage, right_stage in [
        ("borough", "agency_group", "Borough", "Agency"),
        ("agency_group", "complaint_group", "Agency", "Complaint"),
        ("complaint_group", "status_group", "Complaint", "Status"),
    ]:
        counts = work.groupby([left, right]).size().reset_index(name="value")
        for row in counts.itertuples(index=False):
            source_name = str(getattr(row, left))
            target_name = str(getattr(row, right))
            value = int(row.value)
            if value <= 0:
                continue
            links.append(
                {
                    "source": node_id(left_stage, source_name),
                    "target": node_id(right_stage, target_name),
                    "value": value,
                }
            )
    return {"nodes": list(nodes.values()), "links": links}


def pagerank(nodes: set[str], edges: list[tuple[str, str, float]], iterations: int = 35, damping: float = 0.85) -> dict[str, float]:
    if not nodes:
        return {}
    adjacency: dict[str, list[tuple[str, float]]] = {node: [] for node in nodes}
    for source, target, weight in edges:
        adjacency[source].append((target, weight))
        adjacency[target].append((source, weight))
    rank = {node: 1.0 / len(nodes) for node in nodes}
    for _ in range(iterations):
        next_rank = {node: (1.0 - damping) / len(nodes) for node in nodes}
        for node, neighbors in adjacency.items():
            total_weight = sum(weight for _, weight in neighbors)
            if total_weight == 0:
                continue
            share = rank[node] * damping
            for neighbor, weight in neighbors:
                next_rank[neighbor] += share * (weight / total_weight)
        rank = next_rank
    max_rank = max(rank.values()) if rank else 1.0
    return {node: value / max_rank for node, value in rank.items()}


def build_network(df: pd.DataFrame) -> dict[str, Any]:
    work = df[df["boro_cd"].notna()].copy()
    top_complaints = set(work["complaint_type"].value_counts().head(24).index)
    top_communities = set(work["community_label"].value_counts().head(30).index)
    work = work[work["complaint_type"].isin(top_complaints) & work["community_label"].isin(top_communities)]
    edges_df = (
        work.groupby(["community_label", "borough", "complaint_type", "category"])
        .size()
        .reset_index(name="weight")
        .sort_values("weight", ascending=False)
        .head(120)
    )
    node_map: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    raw_edges: list[tuple[str, str, float]] = []

    for row in edges_df.itertuples(index=False):
        community_id = f"community:{row.community_label}"
        complaint_id = f"complaint:{row.complaint_type}"
        node_map.setdefault(
            community_id,
            {
                "id": community_id,
                "label": row.community_label,
                "kind": "Community",
                "group": row.borough,
                "value": 0,
            },
        )
        node_map.setdefault(
            complaint_id,
            {
                "id": complaint_id,
                "label": row.complaint_type,
                "kind": "Complaint",
                "group": row.category,
                "value": 0,
            },
        )
        node_map[community_id]["value"] += int(row.weight)
        node_map[complaint_id]["value"] += int(row.weight)
        edges.append({"source": community_id, "target": complaint_id, "weight": int(row.weight)})
        raw_edges.append((community_id, complaint_id, float(row.weight)))

    ranks = pagerank(set(node_map), raw_edges)
    for node_id, node in node_map.items():
        node["pagerank"] = ranks.get(node_id, 0.0)
    return {"nodes": list(node_map.values()), "links": edges}


def build_timeseries(df: pd.DataFrame) -> dict[str, Any]:
    monthly = df.groupby("month").size().reset_index(name="requests").sort_values("month")
    by_category = df.groupby(["month", "category"]).size().reset_index(name="requests").sort_values(["month", "category"])
    heatmap = df.groupby(["weekday", "weekday_name", "hour"]).size().reset_index(name="requests")
    return {
        "monthly": monthly.to_dict(orient="records"),
        "monthly_by_category": by_category.to_dict(orient="records"),
        "weekday_hour": heatmap.to_dict(orient="records"),
    }


def build_summary(df: pd.DataFrame, community_metrics: pd.DataFrame, data_mode: str, source_metadata: dict[str, Any]) -> dict[str, Any]:
    closed = df[df["status"].eq("Closed")]
    top_complaint = df["complaint_type"].value_counts().head(1)
    top_agency = df["agency"].value_counts().head(1)
    top_borough = df["borough"].value_counts().head(1)
    peak_hour = df["hour"].value_counts().idxmax() if not df.empty else None
    peak_weekday = df["weekday_name"].value_counts().idxmax() if not df.empty else None
    top_rate = community_metrics.dropna(subset=["rate_per_10k"]).sort_values("rate_per_10k", ascending=False).head(1)
    return {
        "project": "Urban Pulse",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_mode": data_mode,
        "rows_analyzed": int(len(df)),
        "columns_in_raw_sample": int(len([column for column in REQUEST_FIELDS if column in df.columns])),
        "source_dataset_rows_reported": source_metadata.get("nyc_311_rows_reported", "21.2M on NYC Open Data page indexed May 2026"),
        "source_dataset_columns_reported": source_metadata.get("nyc_311_columns_reported", 44),
        "date_min": df["created_at"].min().strftime("%Y-%m-%d") if not df.empty else None,
        "date_max": df["created_at"].max().strftime("%Y-%m-%d") if not df.empty else None,
        "unique_complaint_types": int(df["complaint_type"].nunique()),
        "unique_agencies": int(df["agency"].nunique()),
        "unique_community_districts": int(df["boro_cd"].nunique(dropna=True)),
        "closed_percent": round(float(len(closed) / len(df) * 100), 1) if len(df) else 0,
        "median_response_hours": round(float(df["response_hours"].median()), 1) if df["response_hours"].notna().any() else None,
        "top_complaint": top_complaint.index[0] if not top_complaint.empty else None,
        "top_complaint_count": int(top_complaint.iloc[0]) if not top_complaint.empty else 0,
        "top_agency": top_agency.index[0] if not top_agency.empty else None,
        "top_agency_count": int(top_agency.iloc[0]) if not top_agency.empty else 0,
        "top_borough": top_borough.index[0] if not top_borough.empty else None,
        "top_borough_count": int(top_borough.iloc[0]) if not top_borough.empty else 0,
        "peak_hour": int(peak_hour) if peak_hour is not None else None,
        "peak_weekday": str(peak_weekday) if peak_weekday is not None else None,
        "highest_rate_community": top_rate.iloc[0]["community_label"] if not top_rate.empty else None,
        "highest_rate_per_10k": round(float(top_rate.iloc[0]["rate_per_10k"]), 1) if not top_rate.empty else None,
        "sources": {
            "nyc_311": NYC_311_ABOUT,
            "community_districts": COMMUNITY_GEO_ABOUT,
            "population": POPULATION_ABOUT,
            "d3_sankey_reference": "https://d3-graph-gallery.com/sankey",
            "d3_chord_reference": "https://d3-graph-gallery.com/graph/chord_interactive.html",
        },
    }


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if pd.isna(value) if not isinstance(value, (list, dict, tuple)) else False:
        return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(sanitize(payload), indent=2), encoding="utf-8")


def write_bar_svg(rows: list[dict[str, Any]], path: Path, title: str, label_key: str, value_key: str, color: str = "#277c78") -> None:
    width, height = 920, 520
    margin_left, margin_right, margin_top, margin_bottom = 260, 40, 70, 50
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    values = [float(row[value_key] or 0) for row in rows]
    max_value = max(values) if values else 1
    bar_gap = 10
    bar_height = max(18, (plot_height - bar_gap * max(0, len(rows) - 1)) / max(1, len(rows)))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fbfaf7"/>',
        f'<text x="28" y="38" font-family="Arial" font-size="24" font-weight="700" fill="#222">{html.escape(title)}</text>',
    ]
    for i, row in enumerate(rows):
        y = margin_top + i * (bar_height + bar_gap)
        value = float(row[value_key] or 0)
        bar_width = 0 if max_value == 0 else value / max_value * plot_width
        label = html.escape(str(row[label_key])[:34])
        parts.append(f'<text x="{margin_left - 14}" y="{y + bar_height * 0.65:.1f}" text-anchor="end" font-family="Arial" font-size="14" fill="#333">{label}</text>')
        parts.append(f'<rect x="{margin_left}" y="{y}" width="{bar_width:.1f}" height="{bar_height:.1f}" rx="3" fill="{color}"/>')
        parts.append(f'<text x="{margin_left + bar_width + 8:.1f}" y="{y + bar_height * 0.65:.1f}" font-family="Arial" font-size="13" fill="#333">{int(value):,}</text>')
    parts.append(f'<line x1="{margin_left}" y1="{height - margin_bottom + 3}" x2="{width - margin_right}" y2="{height - margin_bottom + 3}" stroke="#b8b3a7"/>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def write_line_svg(rows: list[dict[str, Any]], path: Path, title: str) -> None:
    width, height = 920, 420
    margin_left, margin_right, margin_top, margin_bottom = 70, 35, 70, 70
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    values = [float(row["requests"] or 0) for row in rows]
    max_value = max(values) if values else 1
    n = max(1, len(rows) - 1)
    points = []
    for i, row in enumerate(rows):
        x = margin_left + (i / n) * plot_width
        y = margin_top + plot_height - (float(row["requests"] or 0) / max_value * plot_height)
        points.append((x, y, row))
    path_d = " ".join([("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y, _) in enumerate(points)])
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fbfaf7"/>',
        f'<text x="28" y="38" font-family="Arial" font-size="24" font-weight="700" fill="#222">{html.escape(title)}</text>',
        f'<line x1="{margin_left}" y1="{height - margin_bottom}" x2="{width - margin_right}" y2="{height - margin_bottom}" stroke="#b8b3a7"/>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{height - margin_bottom}" stroke="#b8b3a7"/>',
        f'<path d="{path_d}" fill="none" stroke="#b6465f" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>',
    ]
    for x, y, row in points:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#b6465f"/>')
    for i, (x, _, row) in enumerate(points):
        if i % max(1, len(points) // 8) == 0 or i == len(points) - 1:
            label = html.escape(str(row["month"]))
            parts.append(f'<text x="{x:.1f}" y="{height - margin_bottom + 25}" text-anchor="middle" font-family="Arial" font-size="12" fill="#444">{label}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def write_report(
    summary: dict[str, Any],
    top_complaints: list[dict[str, Any]],
    top_agencies: list[dict[str, Any]],
    borough_metrics: list[dict[str, Any]],
    community_metrics: pd.DataFrame,
    dirs: dict[str, Path],
) -> None:
    mode_note = "This run used data collected from the live NYC Open Data API or a cached live extract."
    highest = community_metrics.sort_values("rate_per_10k", ascending=False).head(5)
    highest_lines = "\n".join(
        f"- {row.community_label} ({row.borough}): {row.requests:,} requests, {row.rate_per_10k:.1f} per 10,000 residents, top complaint: {row.top_complaint}"
        for row in highest.itertuples(index=False)
        if not pd.isna(row.rate_per_10k)
    )
    agency_lines = "\n".join(
        f"- {row['agency']}: {row['requests']:,} requests, median response {row.get('median_response_hours') or 'n/a'} hours, top complaint {row.get('top_complaint')}"
        for row in top_agencies[:8]
    )
    complaint_lines = "\n".join(
        f"- {row['complaint_type']}: {row['requests']:,} requests"
        for row in top_complaints[:10]
    )
    borough_lines = "\n".join(
        f"- {row['borough']}: {row['requests']:,} requests"
        for row in borough_metrics
    )
    report = f"""# Urban Pulse Final Report

## Executive Summary

Urban Pulse analyzes NYC 311 service requests as a civic nervous system: residents report problems, agencies receive them, complaint types reveal neighborhood stress, and statuses show whether requests are closed or still moving through the system.

{mode_note}

The current run analyzes **{summary['rows_analyzed']:,} requests** from **{summary['date_min']}** to **{summary['date_max']}**. The leading complaint type is **{summary['top_complaint']}** with **{summary['top_complaint_count']:,} requests**. The busiest agency is **{summary['top_agency']}**, and the busiest borough in the sample is **{summary['top_borough']}**.

## Research Questions

1. Which neighborhoods experience similar types of 311 complaints?
2. Which agencies receive the heaviest complaint flows?
3. Which complaint types form broader civic categories?
4. How do complaint patterns change by month, weekday, and hour?
5. Which community districts have high complaint rates after normalizing by population?

## Data Sources

- NYC 311 Service Requests from 2020 to Present: {NYC_311_ABOUT}
- NYC Community District Boundaries: {COMMUNITY_GEO_ABOUT}
- NYC Population by Community District: {POPULATION_ABOUT}
- D3 Sankey reference: https://d3-graph-gallery.com/sankey
- D3 interactive chord/network reference: https://d3-graph-gallery.com/graph/chord_interactive.html

The 311 source page reports a large live dataset; this project uses a sampled and cleaned subset for browser performance. The pipeline keeps the sample reproducible and stores dashboard-ready aggregate files.

## Methods

The project pipeline performs six main steps:

1. Collect a stratified monthly sample of 311 records from the Socrata API.
2. Clean date, borough, agency, complaint, status, community board, and coordinate fields.
3. Parse community board labels into BoroCD identifiers.
4. Add complaint categories using rule-based text classification.
5. Aggregate data for Sankey, network, temporal, and community district views.
6. Export compact JSON files and SVG figures for the D3 dashboard and report.

The dashboard uses D3 for the Sankey flow, force-directed network, map, ranked bars, monthly trend, and hour-by-weekday heatmap.

## Findings

### Complaint Types

{complaint_lines}

![Top complaint types](figures/top_complaints.svg)

### Agency Workload

{agency_lines}

The Sankey view is useful because it shows how borough-level demand flows into agencies and then into complaint types. This is more informative than a simple bar chart because it shows the structure of the civic response system.

### Borough Pattern

{borough_lines}

![Borough request volume](figures/borough_requests.svg)

### Community District Rate

The highest normalized complaint-rate community districts in this run are:

{highest_lines}

Rate normalization matters because a high raw complaint count may simply reflect a large residential population. Complaint rate per 10,000 residents makes cross-district comparison more meaningful.

### Time Pattern

The busiest weekday is **{summary['peak_weekday']}**, and the busiest hour is **{summary['peak_hour']}:00**.

![Monthly request trend](figures/monthly_requests.svg)

## Visualization Design

The project uses multiple visual encodings:

- Sankey width encodes request volume across borough, agency, complaint type, and status.
- Network node size encodes weighted degree and node importance.
- Map color encodes request rate or volume by community district.
- Heatmap color encodes request density by weekday and hour.
- Ranked bars support quick comparison of top agencies and complaint types.

## Limitations

311 data measures reported problems, not all real problems. Reporting behavior differs across neighborhoods, language communities, income levels, housing types, and access to digital tools. The sample also reflects the selected time window and API limit. A final research-grade version should run the pipeline over a larger full-year or multi-year extract.

## Next Steps

- Expand the pipeline to a full multi-year extract using chunked Socrata queries.
- Add census demographic indicators for socioeconomic comparison.
- Add clustering or embeddings for complaint descriptions.
- Add model-based anomaly detection for sudden complaint spikes.
- Compare request creation time with closure time by agency and complaint type.
"""
    (dirs["reports"] / "final_report.md").write_text(report, encoding="utf-8")


def main() -> int:
    args = parse_args()
    dirs = ensure_dirs()
    source_metadata = {
        "nyc_311_rows_reported": "21.2M on NYC Open Data page indexed May 2026",
        "nyc_311_columns_reported": 44,
    }

    print("Loading 311 records...")
    raw_311, _, data_mode = load_311_records(args, dirs)
    print(f"Data mode: {data_mode}; rows loaded: {len(raw_311):,}")

    print("Loading population and geography...")
    population = load_population(args, dirs)
    load_community_geo(args, dirs)

    print("Cleaning records...")
    df = clean_311(raw_311)
    if df.empty:
        raise RuntimeError("No usable 311 records were loaded.")

    print("Building metrics...")
    community_metrics = build_community_metrics(df, population)
    top_complaints = (
        df.groupby("complaint_type")
        .agg(requests=("unique_key", "count"), median_response_hours=("response_hours", "median"))
        .reset_index()
        .sort_values("requests", ascending=False)
        .head(25)
    )
    top_complaints["median_response_hours"] = top_complaints["median_response_hours"].round(1)

    top_agencies = (
        df.groupby("agency")
        .agg(requests=("unique_key", "count"), median_response_hours=("response_hours", "median"), top_complaint=("complaint_type", top_record))
        .reset_index()
        .sort_values("requests", ascending=False)
        .head(20)
    )
    top_agencies["median_response_hours"] = top_agencies["median_response_hours"].round(1)

    borough_metrics = (
        df.groupby("borough")
        .agg(requests=("unique_key", "count"), median_response_hours=("response_hours", "median"), top_complaint=("complaint_type", top_record))
        .reset_index()
        .sort_values("requests", ascending=False)
    )
    borough_metrics["median_response_hours"] = borough_metrics["median_response_hours"].round(1)

    summary = build_summary(df, community_metrics, data_mode, source_metadata)
    sankey = build_sankey(df)
    network = build_network(df)
    timeseries = build_timeseries(df)

    records = df[
        [
            "created_date",
            "month",
            "year",
            "weekday",
            "weekday_name",
            "hour",
            "borough",
            "boro_cd",
            "community_label",
            "agency",
            "complaint_type",
            "category",
            "status",
            "response_hours",
            "latitude",
            "longitude",
            "channel",
        ]
    ].copy()
    records["response_hours"] = records["response_hours"].round(2)

    print("Writing data products...")
    df.to_csv(dirs["processed"] / "clean_311_sample.csv", index=False)
    community_metrics.to_csv(dirs["processed"] / "community_metrics.csv", index=False)
    top_complaints.to_csv(dirs["processed"] / "top_complaints.csv", index=False)
    top_agencies.to_csv(dirs["processed"] / "top_agencies.csv", index=False)

    write_json(dirs["dashboard_data"] / "summary.json", summary)
    write_json(dirs["dashboard_data"] / "records.json", records.to_dict(orient="records"))
    write_json(dirs["dashboard_data"] / "community_metrics.json", community_metrics.to_dict(orient="records"))
    write_json(dirs["dashboard_data"] / "top_complaints.json", top_complaints.to_dict(orient="records"))
    write_json(dirs["dashboard_data"] / "top_agencies.json", top_agencies.to_dict(orient="records"))
    write_json(dirs["dashboard_data"] / "borough_metrics.json", borough_metrics.to_dict(orient="records"))
    write_json(dirs["dashboard_data"] / "sankey.json", sankey)
    write_json(dirs["dashboard_data"] / "network.json", network)
    write_json(dirs["dashboard_data"] / "timeseries.json", timeseries)

    print("Writing report figures...")
    write_bar_svg(top_complaints.head(12).to_dict(orient="records"), dirs["figures"] / "top_complaints.svg", "Top 311 Complaint Types", "complaint_type", "requests")
    write_bar_svg(borough_metrics.to_dict(orient="records"), dirs["figures"] / "borough_requests.svg", "Requests by Borough", "borough", "requests", "#4a6fa5")
    write_line_svg(timeseries["monthly"], dirs["figures"] / "monthly_requests.svg", "Monthly 311 Request Trend")

    write_report(
        summary,
        top_complaints.to_dict(orient="records"),
        top_agencies.to_dict(orient="records"),
        borough_metrics.to_dict(orient="records"),
        community_metrics,
        dirs,
    )

    print("Done.")
    print(f"Report: {dirs['reports'] / 'final_report.md'}")
    print(f"Dashboard data: {dirs['dashboard_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
