"""
IASR scraper — Investment Association Sector Rankings

Source: The Investment Association — Full Figures (monthly)
URL: https://www.theia.org/industry-data/fund-statistics/full-figures

Downloads the latest "All Tables" PDF, finds the "SECTOR RANKINGS" table, and
extracts Funds Under Management (£bn) and Net Retail Sales (£m) for all IA sectors.

Column layout is detected entirely from context: the "£bn" and "£m" sub-headers
on the rankings page define the value-column positions; the "IA Sector" labels
flanking each value column define the name-column positions. No x-coordinates
are hardcoded — all boundaries are computed from what is actually on the page.

Usage:
  cd IASR
  python scraper.py
"""

import os
import re
import sys
from collections import defaultdict

import pdfplumber
import requests
from bs4 import BeautifulSoup

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PAGE_URL = "https://www.theia.org/industry-data/fund-statistics/full-figures"
BASE_URL = "https://www.theia.org"

_MONTH_MAP = {
    "january": "01", "february": "02", "march": "03", "april": "04",
    "may": "05", "june": "06", "july": "07", "august": "08",
    "september": "09", "october": "10", "november": "11", "december": "12",
}

# Number pattern: optional minus, digits/commas, decimal point, digits
_NUM_PAT = re.compile(r"^-?[\d,]+\.[\d]+$")

# Sector name → FUNDMAN code
_FUM_TO_CODE = {
    "Global":                                       "IASR.FUNDMAN.GLOBAL.M",
    "UK All Companies":                             "IASR.FUNDMAN.UKALLCOMP.M",
    "North America":                                "IASR.FUNDMAN.NRAM.M",
    "Mixed Investment 40-85% Shares":               "IASR.FUNDMAN.MIXINV4085SHARE.M",
    "Volatility Managed":                           "IASR.FUNDMAN.VOLMANAG.M",
    "Europe Excluding UK":                          "IASR.FUNDMAN.EUREXCLUDUK.M",
    "£ Corporate Bond":                             "IASR.FUNDMAN.GBPCORPBOND.M",
    "Mixed Investment 20-60% Shares":               "IASR.FUNDMAN.MIXINV2060SHARE.M",
    "Global Emerging Markets":                      "IASR.FUNDMAN.GLOBEMMARK.M",
    "£ Strategic Bond":                             "IASR.FUNDMAN.GBPSTRATBOND.M",
    "Short Term Money Market":                      "IASR.FUNDMAN.SHORTTERMMONMARK.M",
    "Asia Pacific Excluding Japan":                 "IASR.FUNDMAN.APEXJ.M",
    "UK Equity Income":                             "IASR.FUNDMAN.UKEQUITINC.M",
    "Mixed Bond":                                   "IASR.FUNDMAN.MIXBOND.M",
    "Flexible Investment":                          "IASR.FUNDMAN.FLEXINV.M",
    "Corporate Bond":                               "IASR.FUNDMAN.CORPBOND.M",
    "Japan":                                        "IASR.FUNDMAN.JPN.M",
    "Global Equity Income":                         "IASR.FUNDMAN.GLOBEQINC.M",
    "Targeted Absolute Return":                     "IASR.FUNDMAN.TARGABSRET.M",
    "Specialist":                                   "IASR.FUNDMAN.SPETIALIST.M",
    "UK Gilts":                                     "IASR.FUNDMAN.UKGILT.M",
    "Government Bond":                              "IASR.FUNDMAN.GOVBOND.M",
    "£ High Yield":                                 "IASR.FUNDMAN.GBPHIGHYIELD.M",
    "Technology and Technology Innovation":         "IASR.FUNDMAN.TECHANDTECHINN.M",
    "Property Other":                               "IASR.FUNDMAN.PROPERTYOTHER.M",
    "Infrastructure":                               "IASR.FUNDMAN.INFRASTRUCTURE.M",
    "UK Smaller Companies":                         "IASR.FUNDMAN.UKSMALLCOMP.M",
    "Mixed Investment 0-35% Shares":                "IASR.FUNDMAN.MIXINV035SHARE.M",
    "Specialist Bond":                              "IASR.FUNDMAN.SPECBOND.M",
    "Global Inflation Linked Bond":                 "IASR.FUNDMAN.GLOBINFLINKBOND.M",
    "North American Smaller Companies":             "IASR.FUNDMAN.NRAMSMALLCOMP.M",
    "High Yield Bond":                              "IASR.FUNDMAN.HIGHYIELDBOND.M",
    "UK Index Linked Gilts":                        "IASR.FUNDMAN.UKINDEXLINKGILT.M",
    "India/Indian Subcontinent":                    "IASR.FUNDMAN.INDSUBCONTIN.M",
    "Healthcare":                                   "IASR.FUNDMAN.HEALTHCARE.M",
    "UK Direct Property":                           "IASR.FUNDMAN.UKDIRECTPROPER.M",
    "Financials and Financial Innovation":          "IASR.FUNDMAN.FINANDFININN.M",
    "Global Emerging Markets Bond - Hard Currency": "IASR.FUNDMAN.GLOBEMMARKHARDCUR.M",
    "Global Emerging Markets Bond - Local Currency":"IASR.FUNDMAN.GLOBEMMARKLOCCUR.M",
    "Standard Money Market":                        "IASR.FUNDMAN.STANDMONMARK.M",
    "Europe Including UK":                          "IASR.FUNDMAN.EURPINCUK.M",
    "China/Greater China":                          "IASR.FUNDMAN.CHNGREATCHN.M",
    "Commodities and Natural Resources":            "IASR.FUNDMAN.COMMODNATRES.M",
    "European Smaller Companies":                   "IASR.FUNDMAN.EURPSMALLCOMP.M",
    "Global Emerging Markets Bond - Blended":       "IASR.FUNDMAN.GLOBEMMARKBLEND.M",
    "Asia Pacific Including Japan":                 "IASR.FUNDMAN.ASIAPACINCJPN.M",
    "Latin America":                                "IASR.FUNDMAN.LAM.M",
    "Total":                                        "IASR.FUNDMAN.TOTAL.M",
    "Global Bonds":                                 "IASR.FUNDMAN.GLOBALBONDS.M",
    "Technology and Telecommunications":            "IASR.FUNDMAN.TECHNOLOGYANDTELECOMM.M",
    "UK Equity and Bond Income":                    "IASR.FUNDMAN.UKEQUITYBONDINCOME.M",
    "Japanese Smaller Companies":                   "IASR.FUNDMAN.JPNSMALLCOMPANIES.M",
    "Property":                                     "IASR.FUNDMAN.PROPERTY.M",
    "Personal Pensions":                            "IASR.FUNDMAN.PERSONALPENSIONS.M",
    "Protected":                                    "IASR.FUNDMAN.PROTECTED.M",
}

# Sector name → NETRETSALE code
_NRS_TO_CODE = {
    "Short Term Money Market":                      "IASR.NETRETSALE.SHORTTERMMONMARK.M",
    "North America":                                "IASR.NETRETSALE.NRAM.M",
    "Europe Excluding UK":                          "IASR.NETRETSALE.EUREXUK.M",
    "Global Emerging Markets":                      "IASR.NETRETSALE.GLOBEMMARK.M",
    "Global":                                       "IASR.NETRETSALE.GLOBAL.M",
    "Technology and Technology Innovation":         "IASR.NETRETSALE.TECHANDTECHINN.M",
    "High Yield Bond":                              "IASR.NETRETSALE.HIGHYIELDBOND.M",
    "Mixed Bond":                                   "IASR.NETRETSALE.MIXBOND.M",
    "Global Equity Income":                         "IASR.NETRETSALE.GLOBEQINC.M",
    "Targeted Absolute Return":                     "IASR.NETRETSALE.TARGETABSRET.M",
    "Specialist Bond":                              "IASR.NETRETSALE.SPECIALBOND.M",
    "Japan":                                        "IASR.NETRETSALE.JPN.M",
    "Mixed Investment 40-85% Shares":               "IASR.NETRETSALE.MIXINV4085SHARE.M",
    "Standard Money Market":                        "IASR.NETRETSALE.STANDMONMARK.M",
    "Global Emerging Markets Bond - Hard Currency": "IASR.NETRETSALE.GLOBEMMARKHARDCUR.M",
    "Asia Pacific Excluding Japan":                 "IASR.NETRETSALE.APEXJ.M",
    "Financials and Financial Innovation":          "IASR.NETRETSALE.FINANDFININN.M",
    "Global Emerging Markets Bond - Blended":       "IASR.NETRETSALE.GLOBEMMARKBLEND.M",
    "Global Emerging Markets Bond - Local Currency":"IASR.NETRETSALE.GLOBEMMARKLOCCUR.M",
    "Latin America":                                "IASR.NETRETSALE.LAM.M",
    "Asia Pacific Including Japan":                 "IASR.NETRETSALE.ASIAPACINCJPN.M",
    "UK Index Linked Gilts":                        "IASR.NETRETSALE.UKINDLINKGILT.M",
    "European Smaller Companies":                   "IASR.NETRETSALE.EURSMALLCOMP.M",
    "UK Direct Property":                           "IASR.NETRETSALE.UKDIRECTPROPER.M",
    "Global Inflation Linked Bond":                 "IASR.NETRETSALE.GLOBINFLINKBOND.M",
    "Commodities and Natural Resources":            "IASR.NETRETSALE.COMMNATRES.M",
    "Flexible Investment":                          "IASR.NETRETSALE.FLEXINV.M",
    "India/Indian Subcontinent":                    "IASR.NETRETSALE.INDSUBCONT.M",
    "Specialist":                                   "IASR.NETRETSALE.SPECIALIST.M",
    "Europe Including UK":                          "IASR.NETRETSALE.EURPINCUK.M",
    "£ Strategic Bond":                             "IASR.NETRETSALE.GBPSTARTBOND.M",
    "£ High Yield":                                 "IASR.NETRETSALE.GBPHIGHYIELD.M",
    "Property Other":                               "IASR.NETRETSALE.PROPERTYOTHER.M",
    "UK Gilts":                                     "IASR.NETRETSALE.UKGILT.M",
    "Mixed Investment 0-35% Shares":                "IASR.NETRETSALE.MIXINV035SHARE.M",
    "Government Bond":                              "IASR.NETRETSALE.GOVBOND.M",
    "China/Greater China":                          "IASR.NETRETSALE.CHNGREATCHN.M",
    "Volatility Managed":                           "IASR.NETRETSALE.VOLATMANAGE.M",
    "North American Smaller Companies":             "IASR.NETRETSALE.NRAMSMALLCOMP.M",
    "UK Smaller Companies":                         "IASR.NETRETSALE.UKSMALLCOMP.M",
    "Healthcare":                                   "IASR.NETRETSALE.HEALTHCARE.M",
    "Infrastructure":                               "IASR.NETRETSALE.INFRASTRUCTURE.M",
    "UK Equity Income":                             "IASR.NETRETSALE.UKEQINC.M",
    "Mixed Investment 20-60% Shares":               "IASR.NETRETSALE.MIXINV2060SHARE.M",
    "Corporate Bond":                               "IASR.NETRETSALE.CORPBOND.M",
    "£ Corporate Bond":                             "IASR.NETRETSALE.GBPCORPBOND.M",
    "UK All Companies":                             "IASR.NETRETSALE.UKALLCOMP.M",
    "Total":                                        "IASR.NETRETSALE.TOTAL.M",
    "Global Bonds":                                 "IASR.NETRETSALE.GLOBALBONDS.M",
    "Japanese Smaller Companies":                   "IASR.NETRETSALE.JAPANSMALLCOMPANIES.M",
    "UK Equity and Bond Income":                    "IASR.NETRETSALE.EKEQUITYBONDINCOME.M",
    "Technology and Telecommunications":            "IASR.NETRETSALE.TECHNOLOGYANDTELECOMM.M",
    "Property":                                     "IASR.NETRETSALE.PROPERTY.M",
    "Personal Pensions":                            "IASR.NETRETSALE.PERSONALPENSIONOS.M",
    "Protected":                                    "IASR.NETRETSALE.PROTECTED.M",
}


def _detect_column_boundaries(words: list) -> tuple[float, float] | None:
    """
    Detect FUM / NRS column x-boundaries from the rankings sub-header row.

    The sub-header row contains "IA Sector  £bn  IA Sector  £m  IA Sector  £m".
    Strategy:
      1. Find all "£bn" and "£m" tokens — they sit in the sub-header row for
         each of the three columns.
      2. Find all "IA" tokens on the same row — each one marks the left edge of
         a sector-name sub-column.
      3. FUM boundary  = midpoint(£bn.x0, second-IA.x0)
         NRS boundary  = midpoint(first-£m.x0, third-IA.x0)

    Returns (fum_x_max, nrs_x_max) or None if headers are not found.
    """
    # Locate "£bn" — only one should exist and it sits in the sub-header row
    fbn_words = [w for w in words if w["text"] == "£bn"]
    if not fbn_words:
        return None
    fbn = fbn_words[0]
    subheader_top = fbn["top"]

    # Collect all tokens on the same row (within ±3 pt of £bn)
    row = [w for w in words if abs(w["top"] - subheader_top) <= 3]
    row.sort(key=lambda w: w["x0"])

    # "£m" tokens in this row — first = NRS value header, second = ISA value header
    fm_words = [w for w in row if w["text"] == "£m"]
    # "IA" tokens in this row — first = FUM IA, second = NRS IA, third = ISA IA
    ia_words = [w for w in row if w["text"] == "IA"]

    if len(fm_words) < 1 or len(ia_words) < 3:
        return None

    nrs_val_x   = fm_words[0]["x0"]   # £m for Net Retail Sales values
    nrs_name_x  = ia_words[1]["x0"]   # "IA" that starts the NRS sector-name sub-column
    isa_name_x  = ia_words[2]["x0"]   # "IA" that starts the ISA sector-name sub-column

    fum_x_max = (fbn["x0"] + nrs_name_x) / 2   # gap between FUM values and NRS names
    nrs_x_max = (nrs_val_x + isa_name_x) / 2   # gap between NRS values and ISA names

    return fum_x_max, nrs_x_max


def _clean_num(raw: str) -> float | None:
    """Clean and parse a PDF numeric string ('2,074.5', '-3,500.03', '-3500..03')."""
    s = raw.replace(",", "")
    # Fix double-dot rendering artefact (e.g. '-3500..03' → '-3500.03')
    s = re.sub(r"\.{2,}", ".", s)
    try:
        return float(s)
    except ValueError:
        return None


def _is_value_word(text: str) -> bool:
    """
    A value token must have a decimal point and parse as a float after cleaning.
    Pre-cleaning before the check catches artefacts like '-3500..03'.
    """
    cleaned = text.replace(",", "")
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    if "." not in cleaned:
        return False
    try:
        float(cleaned)
        return True
    except ValueError:
        return False


def _parse_column(col_words: list) -> dict:
    """
    Given the words that belong to one PDF column, extract {sector_name: value}.

    Rows are grouped by `top` position (2-pt tolerance).  Within each row the
    rightmost token that is a valid value (decimal float after cleaning) is the
    value; all tokens to its left form the sector name.
    """
    result = {}

    # Group words into rows with 2-pt tolerance
    rows: dict[int, list] = defaultdict(list)
    for w in col_words:
        rows[round(w["top"] / 2) * 2].append(w)

    for top in sorted(rows.keys()):
        row_words = sorted(rows[top], key=lambda w: w["x0"])
        val_idx = None
        for j in range(len(row_words) - 1, -1, -1):
            if _is_value_word(row_words[j]["text"]):
                val_idx = j
                break
        if val_idx is None:
            continue
        name = " ".join(w["text"] for w in row_words[:val_idx]).strip()
        if not name:
            continue
        val = _clean_num(row_words[val_idx]["text"])
        if val is not None:
            result[name] = val

    return result


def _extract_from_pdf(pdf_path: str) -> tuple | None:
    """
    Find the SECTOR RANKINGS page and return (period_str, fum_dict, nrs_dict).

    Column boundaries are derived from the page's own sub-headers — no
    hardcoded x-coordinates.  period_str comes from 'FOR MONTH YEAR' in the
    table title.

    y_tolerance=1 prevents characters from adjacent PDF rows (e.g. the ISA
    column's '0.0' sitting 1.8pt below the NRS row) from bleeding into the
    same word during extraction.

    The rankings table overflows onto the next page where only the "Total" row
    appears.  Totals are read directly from that continuation page using the
    same column boundaries.
    """
    with pdfplumber.open(pdf_path) as pdf:
        pages = pdf.pages
        for page_idx, page in enumerate(pages):
            text = page.extract_text() or ""
            if "sector rankings" not in text.lower():
                continue

            # Period from table title: "FOR MARCH 2026" → "2026-03"
            m = re.search(r"FOR\s+(\w+)\s+(\d{4})", text, re.IGNORECASE)
            if not m:
                continue
            month_mm = _MONTH_MAP.get(m.group(1).lower())
            if not month_mm:
                continue
            period = f"{m.group(2)}-{month_mm}"

            # y_tolerance=1 keeps rows 1.8pt apart from merging into the same word
            words = page.extract_words(y_tolerance=1)

            # Detect column boundaries from the sub-header context
            bounds = _detect_column_boundaries(words)
            if bounds:
                fum_x_max, nrs_x_max = bounds
                print(f"[scraper]   Column boundaries detected: FUM<{fum_x_max:.1f}, NRS<{nrs_x_max:.1f}")
            else:
                print("[scraper]   WARNING: sub-headers not found, skipping page")
                continue

            fum_words = [w for w in words if w["x0"] < fum_x_max]
            nrs_words = [w for w in words if fum_x_max <= w["x0"] < nrs_x_max]

            fum_raw = _parse_column(fum_words)
            nrs_raw = _parse_column(nrs_words)

            # If the "Total" row was not on the rankings page, search forward
            # pages until it is found.  Stop conditions (context-based):
            #   • Total found in both columns
            #   • A page has its own £bn/£m sub-headers → it is a new table
            #   • A page has no words in either column zone → unrelated content
            if "Total" not in fum_raw or "Total" not in nrs_raw:
                for cont_page in pages[page_idx + 1:]:
                    cont_words = cont_page.extract_words(y_tolerance=1)
                    # New table detected on this page → stop searching
                    if _detect_column_boundaries(cont_words):
                        break
                    cont_fum = [w for w in cont_words if w["x0"] < fum_x_max]
                    cont_nrs = [w for w in cont_words if fum_x_max <= w["x0"] < nrs_x_max]
                    # No relevant content → stop searching
                    if not cont_fum and not cont_nrs:
                        break
                    fum_cont = _parse_column(cont_fum)
                    nrs_cont = _parse_column(cont_nrs)
                    if "Total" in fum_cont:
                        fum_raw["Total"] = fum_cont["Total"]
                    if "Total" in nrs_cont:
                        nrs_raw["Total"] = nrs_cont["Total"]
                    if "Total" in fum_raw and "Total" in nrs_raw:
                        print(f"[scraper]   Total row found on continuation page: "
                              f"FUM={fum_raw['Total']:,.1f}  NRS={nrs_raw['Total']:,.1f}")
                        break

            return period, fum_raw, nrs_raw

    return None


def fetch_rates(downloads_dir: str = "downloads") -> dict:
    """
    Fetch the latest IA sector rankings from the full-figures page.

    Returns:
        {"records": [{"date": "YYYY-MM", code: value, ...}]}
    """
    os.makedirs(downloads_dir, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    r = requests.get(PAGE_URL, headers=headers, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # Collect "All tables" PDF links (newest first on the page)
    pdf_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        link_text = a.get_text(strip=True)
        if ".pdf" not in href.lower():
            continue
        if "all tables" not in link_text.lower():
            continue
        full_url = BASE_URL + href if href.startswith("/") else href
        pdf_links.append((link_text, full_url, href))

    print(f"[scraper] Found {len(pdf_links)} 'All tables' PDF(s), processing latest 1")
    pdf_links = pdf_links[:1]

    records = []

    for link_text, pdf_url, href in pdf_links:
        filename = os.path.basename(href)
        pdf_path = os.path.join(downloads_dir, filename)

        if not os.path.exists(pdf_path):
            print(f"[scraper] Downloading {filename}...")
            try:
                resp = requests.get(pdf_url, headers=headers, timeout=120)
                resp.raise_for_status()
                with open(pdf_path, "wb") as f:
                    f.write(resp.content)
            except Exception as e:
                print(f"[scraper] WARNING: Failed to download {filename}: {e}")
                continue
        else:
            print(f"[scraper] Using cached {filename}")

        try:
            result = _extract_from_pdf(pdf_path)
        except Exception as e:
            print(f"[scraper] WARNING: Failed to extract from {filename}: {e}")
            continue

        if not result:
            print(f"[scraper] WARNING: No sector rankings found in {filename}")
            continue

        period, fum_raw, nrs_raw = result
        print(f"[scraper]   {period}: {len(fum_raw)} FUM + {len(nrs_raw)} NRS sectors")

        rec = {"date": period}
        for sector, val in fum_raw.items():
            code = _FUM_TO_CODE.get(sector)
            if code:
                rec[code] = val
            else:
                print(f"[scraper]   WARNING: unmapped FUM sector '{sector}'")

        for sector, val in nrs_raw.items():
            code = _NRS_TO_CODE.get(sector)
            if code:
                rec[code] = val
            else:
                print(f"[scraper]   WARNING: unmapped NRS sector '{sector}'")

        records.append(rec)

    return {"records": records}


if __name__ == "__main__":
    result = fetch_rates()
    for rec in result["records"]:
        print(rec["date"], f"({len(rec)-1} series)")
