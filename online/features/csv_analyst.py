"""Read-only, deterministic CSV/TSV profiles and aggregates.

Every accepted row is validated before a calculation is reported. Limits fail
closed instead of turning a sample into an apparent whole-file total. No model,
network connection, pandas installation, or generated Python is involved.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from decimal import Decimal, InvalidOperation, localcontext

from core.outcome import ask, done, failed, untrusted
from features._workspace import (
    WORKSPACE_SETTINGS,
    read_utf8_file,
    resolve_workspace_path,
)

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 64
MAX_HEADER_CHARS = 120
MAX_CELL_CHARS = 32_768
MAX_GROUPS_SHOWN = 50
MAX_OUTPUT_CHARS = 24_000
_NUMERIC = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
_NONFINITE = {"nan", "+nan", "-nan", "snan", "inf", "+inf", "-inf",
              "infinity", "+infinity", "-infinity"}

TOOL = {
    "name": "csv_analyst",
    "description": (
        "Profile an entire bounded UTF-8 CSV/TSV file or calculate exact decimal "
        "sums, counts, minimums, maximums and 28-significant-digit means, optionally "
        "grouped by a column. Use for numerical questions about local tables, "
        "missing values and data quality. Reads only the configured skill workspace. "
        "Numeric aggregates refuse nonnumeric/nonfinite values; blank values are "
        "excluded and counted. No charts, file editing, or arbitrary code execution."
    ),
    "brief": "Profile local CSV/TSV data or calculate full-file/grouped numeric aggregates.",
    "tier": "extra",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["profile", "aggregate"]},
            "file": {"type": "STRING", "description": "CSV/TSV path relative to the configured skill workspace."},
            "operation": {"type": "STRING", "enum": ["count", "sum", "mean", "min", "max"],
                          "description": "Aggregate operation; count counts rows, or nonblank cells when column is set."},
            "column": {"type": "STRING", "description": "Exact header for aggregation; required except for row count."},
            "group_by": {"type": "STRING", "description": "Optional exact header for grouped results."},
            "delimiter": {"type": "STRING", "enum": [",", "\t", ";", "|"],
                          "description": "Default: tab for .tsv, comma for .csv."},
        },
        "required": ["action", "file"],
    },
}
FEATURE_SETTINGS = WORKSPACE_SETTINGS


def _load_table(text: str, delimiter: str) -> tuple[list[str], list[list[str]], int]:
    """Validate the whole file, including records beyond any visible preview."""
    if "\x00" in text:
        raise ValueError("The file contains NUL bytes and is not a supported text CSV.")
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        header = next(reader)
    except StopIteration:
        raise ValueError("The file is empty; a header row is required.") from None
    except csv.Error as exc:
        raise ValueError(f"The CSV header is malformed: {exc}.") from None
    header = [cell.strip() for cell in header]
    if not header or any(not name for name in header):
        raise ValueError("Every column needs a nonblank header.")
    if len(header) > MAX_COLUMNS:
        raise ValueError(f"The file has more than {MAX_COLUMNS} columns; split the table first.")
    if any(len(name) > MAX_HEADER_CHARS or any(ord(c) < 32 or ord(c) == 127 for c in name)
           for name in header):
        raise ValueError(f"Headers must be at most {MAX_HEADER_CHARS} characters without control characters.")
    if len(set(header)) != len(header):
        raise ValueError("Duplicate column headers are ambiguous; rename them before analysis.")
    rows: list[list[str]] = []
    blank_records = 0
    try:
        for row in reader:
            if not row:
                blank_records += 1
                continue
            if len(row) != len(header):
                raise ValueError(
                    f"CSV record ending at physical line {reader.line_num} has {len(row)} "
                    f"cells; the header has {len(header)}. No aggregate was calculated."
                )
            if any(len(cell) > MAX_CELL_CHARS for cell in row):
                raise ValueError(f"A cell exceeds the {MAX_CELL_CHARS}-character limit.")
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise ValueError(f"The file exceeds {MAX_ROWS} data rows. Split it first; no partial total was calculated.")
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV at physical line {reader.line_num}: {exc}.") from None
    return header, rows, blank_records


def _number(raw: str) -> tuple[Decimal | None, str]:
    text = raw.strip()
    if not text:
        return None, "missing"
    if text.lower() in _NONFINITE:
        return None, "nonfinite"
    if len(text) > 130 or not _NUMERIC.fullmatch(text):
        return None, "nonnumeric"
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None, "nonnumeric"
    if not number.is_finite():
        return None, "nonfinite"
    parts = number.as_tuple()
    if len(parts.digits) > 100 or abs(parts.exponent) > 100:
        return None, "out_of_range"
    return number, "numeric"


def _decimal_text(value: Decimal) -> str:
    if not value:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _short(text: str, length: int = 80) -> str:
    return text if len(text) <= length else text[:length] + "…"


def _profile(header: list[str], rows: list[list[str]]) -> dict:
    columns = []
    for index, name in enumerate(header):
        counts = {"missing": 0, "numeric": 0, "nonnumeric": 0, "nonfinite": 0, "out_of_range": 0}
        for row in rows:
            _, kind = _number(row[index])
            counts[kind] += 1
        columns.append({"name": name, **counts})
    sample_headers = header[:8]
    return {
        "columns": columns,
        "sample": {
            "headers": sample_headers,
            "rows": [[_short(cell) for cell in row[:8]] for row in rows[:3]],
            "display_only": True,
            "cell_content_limit": 80,
            "truncated_cells": sum(len(cell) > 80 for row in rows[:3] for cell in row[:8]),
            "additional_rows_not_shown": max(0, len(rows) - 3),
            "additional_columns_not_shown": max(0, len(header) - 8),
        },
        "numeric_rules": "Plain decimal/scientific notation; no currency symbols or thousands separators. Maximum 100 digits and exponent magnitude 100.",
    }


def _aggregate(header: list[str], rows: list[list[str]], operation: str,
               column: str, group_by: str) -> dict:
    if operation not in {"count", "sum", "mean", "min", "max"}:
        raise ValueError("Choose an aggregate operation: count, sum, mean, min, or max.")
    if not column and operation != "count":
        raise ValueError("A numeric column is required for this aggregate operation.")
    if column and column not in header:
        raise ValueError("The requested aggregate column does not match a header; run profile to see the exact names.")
    if group_by and group_by not in header:
        raise ValueError("The requested group_by column does not match a header; run profile to see the exact names.")
    col_index = header.index(column) if column else None
    group_index = header.index(group_by) if group_by else None
    groups: dict[str, dict] = {}
    # Enough precision for exact addition of every supported decimal, including
    # opposite exponents and 50,000 carry digits. Means have a separate limit.
    with localcontext() as context:
        context.prec = 512
        for row in rows:
            key = row[group_index] if group_index is not None else ""
            group = groups.setdefault(key, {"rows": 0, "missing": 0, "nonnumeric": 0,
                                           "nonfinite": 0, "out_of_range": 0,
                                           "included": 0, "sum": Decimal(0),
                                           "min": None, "max": None})
            group["rows"] += 1
            if col_index is None:
                group["included"] += 1
                continue
            value, kind = _number(row[col_index])
            if kind == "missing":
                group["missing"] += 1
                continue
            if kind != "numeric":
                group[kind] += 1
            if operation == "count":
                group["included"] += 1
                continue
            if kind != "numeric":
                continue
            group["included"] += 1
            group["sum"] += value
            group["min"] = value if group["min"] is None else min(group["min"], value)
            group["max"] = value if group["max"] is None else max(group["max"], value)
    invalid = {name: sum(g[name] for g in groups.values())
               for name in ("nonnumeric", "nonfinite", "out_of_range")}
    if operation != "count" and any(invalid.values()):
        raise ValueError(
            "Numeric aggregation refused because the selected column contains "
            f"{invalid['nonnumeric']} nonnumeric, {invalid['nonfinite']} nonfinite, and "
            f"{invalid['out_of_range']} out-of-range values. Fix those values first; "
            "no partial aggregate was reported. Blank values are allowed and counted separately."
        )
    if not rows and group_index is None:
        groups[""] = {"rows": 0, "missing": 0, "nonnumeric": 0, "nonfinite": 0,
                      "out_of_range": 0, "included": 0, "sum": Decimal(0),
                      "min": None, "max": None}
    results = []
    for key in sorted(groups):
        group = groups[key]
        if operation == "count":
            result: str | int | None = group["included"]
        elif not group["included"]:
            result = None  # All-missing data has no observed numeric total.
        elif operation == "mean":
            with localcontext() as context:
                context.prec = 28
                result = _decimal_text(group["sum"] / group["included"])
        else:
            result = _decimal_text(group[operation])
        item = {"value": result,
                **{field: group[field] for field in
                   ("rows", "included", "missing", "nonnumeric", "nonfinite", "out_of_range")}}
        if group_index is not None:
            item["group"] = _short(key, 160)
            item["group_missing"] = not key.strip()
            if len(key) > 160:
                item["group_truncated"] = True
                item["group_sha256"] = hashlib.sha256(key.encode("utf-8")).hexdigest()
        results.append(item)
    payload = {
        "operation": operation,
        "column": column or None,
        "group_by": group_by or None,
        "count_semantics": "nonblank cells" if column else "rows",
        "missing_values": sum(g["missing"] for g in groups.values()),
        "included_values": sum(g["included"] for g in groups.values()),
        "groups_total": len(results),
        "groups_omitted": max(0, len(results) - MAX_GROUPS_SHOWN),
        "groups": results[:MAX_GROUPS_SHOWN],
        "numeric_results_are_decimal_strings": True,
    }
    if operation == "mean":
        payload["mean_significant_digits"] = 28
    return payload


def _encode(payload: dict) -> str:
    """Bound display size without silently discarding any input observations."""
    def encode() -> str:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    text = encode()
    while len(text) > MAX_OUTPUT_CHARS and len(payload.get("groups", [])) > 1:
        payload["groups"].pop()
        payload["groups_omitted"] += 1
        text = encode()
    if len(text) > MAX_OUTPUT_CHARS and "sample" in payload:
        payload["sample"] = {"omitted": True, "reason": "Output size limit; every row was still profiled."}
        text = encode()
    if len(text) > MAX_OUTPUT_CHARS:
        raise ValueError("The result exceeds the output limit; select fewer columns or shorter group labels.")
    return text


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Arguments must be an object.")
        action = parameters.get("action", "profile")
        file = parameters.get("file")
        if not isinstance(file, str) or not file.strip():
            return ask("csv_analyst", "Which CSV or TSV file in the configured skill workspace should I analyze?")
        if action not in {"profile", "aggregate"}:
            raise ValueError("Choose action profile or aggregate.")
        path = resolve_workspace_path(file, suffixes={".csv", ".tsv"})
        delimiter = parameters.get("delimiter", "\t" if path.suffix.lower() == ".tsv" else ",")
        if delimiter not in (",", "\t", ";", "|"):
            raise ValueError("Supported delimiters are comma, tab, semicolon, and pipe.")
        text = read_utf8_file(path, MAX_BYTES)
        header, rows, blank_records = _load_table(text, delimiter)
        if action == "profile":
            payload = _profile(header, rows)
        else:
            operation = parameters.get("operation", "count")
            column = parameters.get("column", "")
            group_by = parameters.get("group_by", "")
            if not all(isinstance(value, str) for value in (operation, column, group_by)):
                raise ValueError("operation, column, and group_by must be strings.")
            payload = _aggregate(header, rows, operation, column, group_by)
        payload = {"file": file, "action": action, "data_rows": len(rows),
                   "column_count": len(header), "blank_records_ignored": blank_records,
                   "all_data_rows_processed": True, **payload}
        return done("csv_analyst", rows=len(rows), complete=True) + "\n" + untrusted("csv_data", _encode(payload))
    except (ValueError, OSError, UnicodeError, csv.Error) as exc:
        return failed("csv_analyst", "The table could not be analyzed; see the error details.") + "\n" + untrusted("csv_error", str(exc)[:1000])
    except Exception as exc:
        # The loader is another exception boundary, but a plugin should return a
        # useful failure even when invoked directly in a headless test or script.
        return failed("csv_analyst", f"Unexpected {type(exc).__name__}; no result was reported.")


TOOL["handler"] = run
