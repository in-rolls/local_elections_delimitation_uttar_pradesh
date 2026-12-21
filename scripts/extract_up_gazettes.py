#!/usr/bin/env python3
"""Extract 8-column Gram Panchayat reorganization tables from Uttar Pradesh
Extraordinary Gazette PDFs (Directorate of Panchayati Raj, 2020-2025).

The UP Gazette PDFs embed crisp vector tables in legacy Kruti Dev 010 font.
Uses the canonical, tested `local_elections.common.krutidev.to_unicode`
converter from sibling `in-rolls/local_elections` for exact digital extraction
with zero OCR across all 44 downloaded district/block reorganization Gazettes.
"""

import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_ELECTIONS_SRC = REPO_ROOT.parent / "local_elections" / "src"
if LOCAL_ELECTIONS_SRC.exists() and str(LOCAL_ELECTIONS_SRC) not in sys.path:
    sys.path.insert(0, str(LOCAL_ELECTIONS_SRC))

from local_elections.common import krutidev  # noqa: E402

RAW_DIR = REPO_ROOT / "data" / "raw" / "gazettes"
OUT_DIR = REPO_ROOT / "data" / "release"
OUT_CSV = OUT_DIR / "up_gp_delimitation.csv"
OUT_PARQUET = OUT_DIR / "up_gp_delimitation.parquet"

FIELDNAMES = [
    "source_pdf",
    "gazette_date",
    "page",
    "district_hi",
    "old_sl_no",
    "old_block_hi",
    "old_gp_name_hi",
    "old_villages_hi",
    "new_sl_no",
    "new_block_hi",
    "new_gp_name_hi",
    "new_villages_hi",
    "is_urbanized_note",
]


def decode_krutidev(text: str) -> str:
    if not text:
        return ""
    # Collapse spurious space inside matras introduced by PDF glyph kerning.
    cleaned = re.sub(r"([a-zA-Z])\s+([ksShqw`a])", r"\1\2", str(text))
    return " ".join(krutidev.to_unicode(cleaned).split())


def extract_district_from_manifest(manifest_path: Path) -> dict[str, str]:
    if not manifest_path.exists():
        return {}
    m = pd.read_csv(manifest_path)
    out: dict[str, str] = {}
    for r in m.itertuples(index=False):
        desc = str(getattr(r, "description", "") or "")
        pm = re.search(r"\(([^()]{2,30})\)\s*[-/]?\s*20\d{2}", desc)
        if pm:
            out[str(r.pdf_filename)] = pm.group(1).strip()
            continue
        sm = re.search(r"Subject:\s*([^\n]+?)\s+के\s+विकास\s+खण्ड", desc)
        if sm:
            out[str(r.pdf_filename)] = sm.group(1).strip()
    return out


def is_header_row(row: list[str]) -> bool:
    joined = " ".join(c or "" for c in row)
    if re.search(r"iwoZ dh fLFkfr|la'kksf/kr fLFkfr|fodkl|xzke iapk;r dk", joined):
        return True
    stripped = [re.sub(r"\s+", "", c or "") for c in row]
    return stripped[:4] == ["1", "2", "3", "4"]


def parse_pdf(pdf_path: Path, dist_hi: str) -> list[dict]:
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})", pdf_path.name)
    gdate = m_date.group(1) if m_date else ""
    records: list[dict] = []
    cur_old_blk = ""
    cur_new_blk = ""

    with pdfplumber.open(pdf_path) as pdf:
        for p_idx, pg in enumerate(pdf.pages):
            for tbl in pg.extract_tables() or []:
                for raw_row in tbl:
                    if not raw_row or len(raw_row) < 6:
                        continue
                    row = [(c or "").strip() for c in raw_row]
                    if is_header_row(row):
                        continue
                    while len(row) < 8:
                        row.append("")
                    c1, c2, c3, c4, c5, c6, c7, c8 = row[:8]
                    if not any((c2, c3, c4, c6, c7, c8)):
                        continue
                    old_blk = decode_krutidev(c2) if c2 else cur_old_blk
                    new_blk = decode_krutidev(c6) if c6 else cur_new_blk
                    if c2:
                        cur_old_blk = old_blk
                    if c6:
                        cur_new_blk = new_blk
                    new_gp = decode_krutidev(c7)
                    is_urb = any(
                        k in new_gp for k in ("नगर पंचायत", "नगर पालिका", "नगर निगम", "सम्मिलित")
                    )
                    records.append(
                        {
                            "source_pdf": pdf_path.name,
                            "gazette_date": gdate,
                            "page": p_idx + 1,
                            "district_hi": dist_hi,
                            "old_sl_no": re.sub(r"[^0-9]", "", c1),
                            "old_block_hi": old_blk,
                            "old_gp_name_hi": decode_krutidev(c3),
                            "old_villages_hi": decode_krutidev(c4),
                            "new_sl_no": re.sub(r"[^0-9]", "", c5),
                            "new_block_hi": new_blk,
                            "new_gp_name_hi": new_gp,
                            "new_villages_hi": decode_krutidev(c8),
                            "is_urbanized_note": is_urb,
                        }
                    )
    return records


def _parse_worker(args: tuple[str, str]) -> tuple[str, list[dict]]:
    p_str, dist_hi = args
    p = Path(p_str)
    return (p.name, parse_pdf(p, dist_hi))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dist_map = extract_district_from_manifest(RAW_DIR / "acquisition_manifest.csv")
    pdfs = sorted(RAW_DIR.glob("*.pdf"))
    all_rows: list[dict] = []
    pdfs_with_rows = 0
    workers = min(8, os.cpu_count() or 4)
    results: dict[str, list[dict]] = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_parse_worker, (str(p), dist_map.get(p.name, ""))): p.name for p in pdfs}
        for fut in as_completed(futs):
            name, recs = fut.result()
            results[name] = recs
    for p in pdfs:
        recs = results.get(p.name, [])
        if recs:
            pdfs_with_rows += 1
            all_rows.extend(recs)

    df = pd.DataFrame(all_rows, columns=FIELDNAMES)
    df.to_csv(OUT_CSV, index=False)
    df.to_parquet(OUT_PARQUET, index=False)
    print(
        f"Parsed {len(df):,} UP GP reorganization rows from {pdfs_with_rows}/{len(pdfs)} PDFs "
        f"across {df['district_hi'].replace('', pd.NA).nunique()} districts -> {OUT_PARQUET}",
        flush=True,
    )
    if not df.empty:
        print(f"Urbanization/merger note rows: {df['is_urbanized_note'].sum():,}")
        print("\nSample rows:")
        print(
            df[
                [
                    "gazette_date",
                    "district_hi",
                    "old_block_hi",
                    "old_gp_name_hi",
                    "new_gp_name_hi",
                    "is_urbanized_note",
                ]
            ]
            .head(8)
            .to_string(index=False)
        )


if __name__ == "__main__":
    main()
