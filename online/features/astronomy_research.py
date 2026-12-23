"""NASA APOD metadata and bounded Exoplanet Archive catalogue queries.

Reference schemas: https://github.com/nasa/apod-api and
https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html .
Catalogue parameters are not live sky positions or a habitability assessment.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from html.parser import HTMLParser
import json
import math
import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from core import outcome
from memory.config_manager import get_plugin_config
from features._lab_common import fetch_json, relative_output, save_artifact
from features._workspace import get_workspace_root

FEATURE_SETTINGS = {
    "namespace": "astronomy_research", "title": "Astronomy data",
    "fields": [{"key": "nasa_api_key", "label": "NASA API key (optional)",
                "type": "password", "default": "",
                "placeholder": "Leave blank for NASA_API_KEY or limited DEMO_KEY access"}],
}
TOOL = {
    "name": "astronomy_research",
    "description": (
        "Retrieve NASA Astronomy Picture of the Day metadata, or search the NASA "
        "Exoplanet Archive by planet/host name and physical filters. Returns source "
        "links, units and uncertainties. Catalogue data, not observing predictions."
    ),
    "tier": "extra",
    "brief": "NASA APOD and exoplanet catalogue data with physical units.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["apod", "exoplanets"]},
            "date": {"type": "STRING", "description": "APOD date YYYY-MM-DD; omit for the latest available day."},
            "name": {"type": "STRING", "description": "Exoplanet or host name fragment, for example TRAPPIST-1."},
            "limit": {"type": "INTEGER", "description": "1 to 20 exoplanets; default 5."},
            "max_distance_pc": {"type": "NUMBER", "description": "Maximum system distance in parsecs."},
            "min_radius_earth": {"type": "NUMBER", "description": "Minimum planet radius in Earth radii."},
            "max_radius_earth": {"type": "NUMBER", "description": "Maximum planet radius in Earth radii."},
            "min_period_days": {"type": "NUMBER", "description": "Minimum orbital period in days."},
            "max_period_days": {"type": "NUMBER", "description": "Maximum orbital period in days."},
            "sort": {"type": "STRING", "enum": ["name", "distance", "radius", "period", "discovery_year"]},
            "descending": {"type": "BOOLEAN", "description": "Sort descending; default false."},
            "save": {"type": "BOOLEAN", "description": "Save this JSON source snapshot in the configured workspace; default false."},
        },
        "required": ["action"],
    },
}

_SORTS = {"name": "pl_name", "distance": "sy_dist", "radius": "pl_rade",
          "period": "pl_orbper", "discovery_year": "disc_year"}
_FILTERS = {
    "max_distance_pc": ("sy_dist", "<=", 10_000_000.0),
    "min_radius_earth": ("pl_rade", ">=", 1000.0),
    "max_radius_earth": ("pl_rade", "<=", 1000.0),
    "min_period_days": ("pl_orbper", ">=", 1_000_000_000.0),
    "max_period_days": ("pl_orbper", "<=", 1_000_000_000.0),
}
_COLUMNS = (
    "pl_name", "hostname", "discoverymethod", "disc_year", "pl_controv_flag",
    "pl_orbper", "pl_orbpererr1", "pl_orbpererr2", "pl_orbperlim",
    "pl_rade", "pl_radeerr1", "pl_radeerr2", "pl_radelim",
    "pl_bmasse", "pl_bmasseerr1", "pl_bmasseerr2", "pl_bmasselim", "pl_bmassprov",
    "sy_dist", "sy_disterr1", "sy_disterr2",
)
_STRING_COLUMNS = {"pl_name", "hostname", "discoverymethod", "pl_bmassprov"}
_TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
_COLUMN_DOC = "https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html"


class _InputError(ValueError):
    pass


class _SourceError(RuntimeError):
    pass


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _text(value, limit=500):
    if not isinstance(value, str):
        return ""
    parser = _PlainText()
    parser.feed(value[:20_000])
    return " ".join(" ".join(parser.parts).split())[:limit]


def _public_url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return None
    parsed = urlsplit(value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        return None
    query = [(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
             if key.casefold() not in {"api_key", "key", "token", "access_token", "authorization", "signature"}]
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise _InputError("Use a calendar date in YYYY-MM-DD format.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise _InputError("Use a valid calendar date.") from exc
    if parsed < date(1995, 6, 16) or parsed > datetime.now(timezone.utc).date():
        raise _InputError("APOD dates must be between 1995-06-16 and today's UTC date.")
    return parsed


def _apod(parameters):
    api_key = get_plugin_config("astronomy_research").get("nasa_api_key") or os.environ.get("NASA_API_KEY") or "DEMO_KEY"
    if not isinstance(api_key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", api_key.strip()):
        raise _InputError("The NASA API key setting has an invalid format.")
    api_key = api_key.strip()
    params = {"api_key": api_key}
    if "date" in parameters:
        params["date"] = _date(parameters["date"]).isoformat()
    data = fetch_json("https://api.nasa.gov/planetary/apod?" + urlencode(params),
                      allowed_hosts={"api.nasa.gov"}, max_bytes=500_000, timeout=15)
    if not isinstance(data, dict) or not isinstance(data.get("title"), str) or not data.get("date"):
        raise _SourceError("NASA did not return APOD metadata. Check the requested date or try later.")
    try:
        observed_date = _date(data["date"])
    except _InputError as exc:
        raise _SourceError("NASA returned an unexpected APOD date.") from exc
    if "date" in params and data["date"] != params["date"]:
        raise _SourceError("The returned APOD date did not match the requested date.")
    permalink = _public_url(data.get("permalink"))
    source = permalink or f"https://apod.nasa.gov/apod/ap{observed_date:%y%m%d}.html"
    report = {
        "source": "NASA APOD", "date": data["date"], "title": _text(data["title"]),
        "source_url": source, "media_type": _text(data.get("media_type"), 30),
        # In the September 2026 API, url is the article URL and hdurl is the
        # featured image; legacy video URLs are still kept as a separate field.
        "article_or_legacy_media_url": _public_url(data.get("url")),
        "image_url": _public_url(data.get("hdurl")),
        "explanation": _text(data.get("explanation"), 6000),
        "copyright_or_credit": _text(data.get("copyright"), 500) or "Not supplied by the API; consult the source page.",
        "scope": "APOD metadata only; linked media was not downloaded or analyzed.",
    }
    # Even if an upstream metadata field echoes its request URL, never retain
    # the configured key in output files or the conversation.
    if api_key != "DEMO_KEY":
        report = {key: value.replace(api_key, "[redacted]") if isinstance(value, str) else value
                  for key, value in report.items()}
    return report


def _number(value, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _InputError("Physical filters must be numbers in the units specified by the tool.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise _InputError("A physical filter is outside the supported range.") from exc
    if not math.isfinite(number) or not 0 < number <= maximum:
        raise _InputError("Physical filters must be positive, finite numbers within the supported range.")
    return number


def _exoplanets(parameters):
    limit = parameters.get("limit", 5)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise _InputError("Limit must be an integer from 1 to 20.")
    sort = parameters.get("sort", "name")
    if not isinstance(sort, str) or sort not in _SORTS:
        raise _InputError("Sort by name, distance, radius, period or discovery_year.")
    descending = parameters.get("descending", False)
    if not isinstance(descending, bool):
        raise _InputError("Descending must be true or false.")
    clauses = []
    name = parameters.get("name", "")
    if not isinstance(name, str) or len(name) > 80 or any(not (c.isalnum() or c in " .+-()") for c in name):
        raise _InputError("Use a name fragment with letters, numbers, spaces, periods, plus signs, hyphens or parentheses.")
    if name.strip():
        name = name.strip().lower()
        clauses.append(f"(lower(pl_name) like '%{name}%' or lower(hostname) like '%{name}%')")
    numbers = {}
    for key, (column, operator, maximum) in _FILTERS.items():
        if key in parameters:
            numbers[key] = _number(parameters[key], maximum)
            clauses.append(f"{column} {operator} {numbers[key]:.15g}")
    for lower, upper in (("min_radius_earth", "max_radius_earth"), ("min_period_days", "max_period_days")):
        if lower in numbers and upper in numbers and numbers[lower] > numbers[upper]:
            raise _InputError("A minimum filter cannot exceed its corresponding maximum.")
    if sort != "name":
        clauses.append(f"{_SORTS[sort]} is not null")
    query = f"select top {limit} {','.join(_COLUMNS)} from pscomppars"
    if clauses:
        query += " where " + " and ".join(clauses)
    query += f" order by {_SORTS[sort]} {'desc' if descending else 'asc'}"
    if sort != "name":
        query += ", pl_name asc"
    url = _TAP + "?" + urlencode({"query": query, "format": "json"})
    data = fetch_json(url, allowed_hosts={"exoplanetarchive.ipac.caltech.edu"},
                      max_bytes=1_000_000, timeout=20)
    if not isinstance(data, list):
        raise _SourceError("The Exoplanet Archive did not return a catalogue result list.")
    records = []
    for row in data[:limit]:
        if not isinstance(row, dict) or not isinstance(row.get("pl_name"), str):
            raise _SourceError("The Exoplanet Archive returned an invalid planet record.")
        record = {}
        for column in _COLUMNS:
            value = row.get(column)
            if column in _STRING_COLUMNS:
                record[column] = _text(value, 200) or None
            else:
                try:
                    record[column] = value if not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) else None
                except OverflowError:
                    record[column] = None
        records.append(record)
    return {
        "source": "NASA Exoplanet Archive", "table": "pscomppars",
        "source_url": url, "column_definitions_url": _COLUMN_DOC,
        "query": query, "limit": limit, "result_count": len(records),
        "units": {"pl_orbper": "days", "pl_rade": "Earth radii", "pl_bmasse": "Earth masses (see pl_bmassprov)", "sy_dist": "parsecs"},
        "measurement_notes": (
            "err1/err2 retain the source's signed upper/lower uncertainties; lim fields retain source limit flags. "
            "Null means unavailable, not zero. pl_bmasse may be mass or mass*sin(i); inspect pl_bmassprov. "
            "pscomppars combines literature values and may not form a self-consistent parameter set. "
            "These bounded results do not establish habitability or observing visibility."
        ),
        "records": records,
    }


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise _InputError("Parameters must be an object.")
        action = parameters.get("action")
        if not isinstance(action, str) or action not in {"apod", "exoplanets"}:
            raise _InputError("Choose apod or exoplanets.")
        allowed = {"action", "save", "date"} if action == "apod" else {"action", "save", "name", "limit", "sort", "descending", *_FILTERS}
        if set(parameters) - allowed:
            raise _InputError("This action received unsupported fields; arbitrary URLs or SQL are not accepted.")
        save = parameters.get("save", False)
        if not isinstance(save, bool):
            raise _InputError("Save must be true or false.")
        if save:
            get_workspace_root()
        report = _apod(parameters) if action == "apod" else _exoplanets(parameters)
        report["retrieved_utc"] = datetime.now(timezone.utc).isoformat()
        if save:
            path = save_artifact("astronomy", action, ".json", json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"))
            report["saved_file"] = relative_output(path)
        return outcome.done("astronomy_research", operation=action) + "\n" + outcome.untrusted("astronomy", json.dumps(report, ensure_ascii=False, indent=2))
    except (_InputError, _SourceError) as exc:
        return outcome.failed("astronomy_research", str(exc))
    except Exception:
        return outcome.failed("astronomy_research", "The data request or export failed. Check connectivity, workspace settings or service availability. APOD may need a valid NASA key or a later retry if its quota is exhausted.")


TOOL["handler"] = run
