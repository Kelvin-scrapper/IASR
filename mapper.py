"""
IASR mapper — Investment Association Sector Rankings

Raw source: "THE INVESTMENT ASSOCIATION SECTOR RANKINGS FOR <MONTH YEAR>" table
in the IA Full Figures PDF.  Two data columns scraped: Funds Under Management
(£bn) and Net Retail Sales (£m), each with ~47 current sectors plus legacy ones.

Append model: load existing xlsx, deduplicate by YYYY-MM period, sort ascending.

Output format: AfricaAI 2-header-row, monthly-append model.
  Row 0: timeseries CODEs  (from headers.json)
  Row 1: timeseries descriptions
  Row 2+: YYYY-MM | 55 FUNDMAN values | 55 NETRETSALE values
"""

import json
import os
import sys

import openpyxl
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

with open(os.path.join(os.path.dirname(__file__), "headers.json"), encoding="utf-8") as _f:
    COLUMN_HEADERS = json.load(_f)

_CODES = COLUMN_HEADERS["codes"]     # index 0 = None (date), 1..N = series codes
_N_COLS = len(_CODES)                # total columns including date


def _load_existing(existing_path: str) -> list:
    """Load data rows (row 2+) from an existing xlsx."""
    wb = openpyxl.load_workbook(existing_path)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        if row[0] is not None:
            rows.append(list(row[:_N_COLS]))
    return rows


def map_to_output(scraped: dict, existing_path: str = None) -> pd.DataFrame:
    """
    Merge scraped records into existing history and return a sorted DataFrame
    in AfricaAI 2-header-row format.

    scraped: {"records": [{"date": "YYYY-MM", code: value, ...}]}
    """
    rows = []

    if existing_path:
        rows = _load_existing(existing_path)
        print(f"[mapper] Loaded {len(rows)} existing rows")

    existing_dates = {str(r[0]) for r in rows}
    new_count = 0

    if scraped and scraped.get("records"):
        for rec in scraped["records"]:
            d = rec["date"]
            if d not in existing_dates:
                row = [d] + [rec.get(code) for code in _CODES[1:]]
                rows.append(row)
                existing_dates.add(d)
                new_count += 1

    if new_count:
        rows.sort(key=lambda r: str(r[0]))
        print(f"[mapper] Appended {new_count} new row(s)")
    else:
        print("[mapper] No new rows to append")

    out_rows = [COLUMN_HEADERS["codes"], COLUMN_HEADERS["descriptions"]] + rows
    return pd.DataFrame(out_rows)


def build_metadata_rows() -> list:
    meta = []
    for code, desc in zip(COLUMN_HEADERS["codes"][1:], COLUMN_HEADERS["descriptions"][1:]):
        if code is None:
            continue
        unit = "Billions of GBP" if ".FUNDMAN." in code else "Millions of GBP"
        meta.append(
            {
                "CODE":              code,
                "DESCRIPTION":       desc,
                "FREQUENCY":         "M",
                "UNIT":              unit,
                "SOURCE":            "The Investment Association (IA)",
                "SOURCE_URL":        "https://www.theia.org/industry-data/fund-statistics/full-figures",
                "NEXT_RELEASE_DATE": "",
            }
        )
    return meta
