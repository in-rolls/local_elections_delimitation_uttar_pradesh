#!/usr/bin/env python3
"""Extract 8-column Gram Panchayat reorganization tables from Uttar Pradesh
Extraordinary Gazette PDFs (Directorate of Panchayati Raj, 2020-2025).

The UP Gazette PDFs embed crisp vector tables in legacy Kruti Dev 010 font.
Uses legacy_devanagari to decode printed text without OCR.
"""

import os
import re
import sys
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parents[1]
LEGACY_DEV_SRC = REPO_ROOT.parent / "legacy_devanagari" / "src"
if LEGACY_DEV_SRC.exists() and str(LEGACY_DEV_SRC) not in sys.path:
    sys.path.insert(0, str(LEGACY_DEV_SRC))

from legacy_devanagari import krutidev_to_unicode  # noqa: E402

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
    return " ".join(krutidev_to_unicode(cleaned).split())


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
        sm = re.search(r"Subject:\s*(?:जनपद\s+)?([^\n]+?)\s+क[ीे]\s+विकास\s+खण्ड", desc)
        if sm:
            out[str(r.pdf_filename)] = sm.group(1).strip()
    return out


def aligned_rows(table, filename, previous):
    """Use the printed column bands, independent of extra PDF ruling lines."""
    rows = list(zip(table.extract(), table.rows))
    if not rows or len(rows[0][0]) < 6:
        return [], previous
    for i, (texts, row) in enumerate(rows[:8]):
        digits = [v for v in texts if v]
        if digits not in [
            list(s) for s in ("12341234", "12345678", "123451234", "123456789")
        ]:
            continue
        bands = [box[0] for v, box in zip(texts, row.cells) if v]
        order = list(range(8))
        if len(bands) == 9:
            # Omit the old Nyaya Panchayat column. In one order both
            # halves print the block before the serial (page 2 headings).
            order = (
                [2, 0, 3, 4, 6, 5, 7, 8]
                if filename.endswith("167033.pdf")
                else [0, 1, 3, 4, 5, 6, 7, 8]
            )
        start = i + 1
        rows = rows[start:]
        break
    else:
        if filename.endswith("400920.pdf"):
            # The Jalaun headings are outlines, with eight ruled cells.
            bands = [b[0] for b in rows[1][1].cells if b]
            order = list(range(8))
            rows = rows[3:]
        elif filename.endswith("493897.pdf") and previous:
            # Continuation pages repeat the grid without the numbering.
            bands, order = previous
        else:
            raise ValueError(f"Unknown table header in {filename}")
    if len(bands) != max(order) + 1:
        raise ValueError(f"Unexpected grid in {filename}")

    result = []
    # Some PDFs draw both a spanning box and smaller boxes inside it.
    # The outer cell already contains every glyph of the inner cells.
    boxes = [b for _, row in rows for b in row.cells if b]
    nested = {
        box
        for box in boxes
        if any(
            other != box
            and other[0] <= box[0]
            and other[1] <= box[1]
            and other[2] >= box[2]
            and other[3] >= box[3]
            for other in boxes
        )
    }
    for texts, row in rows:
        # In Aligarh the entire grid shifts by up to nine points under
        # the heading. Follow the actual rules when every band agrees.
        starts = [box[0] for box in row.cells if box]
        aligned = len(starts) == len(bands) and all(
            abs(x - y) < 12 for x, y in zip(starts, bands)
        )
        boundaries = starts if aligned else bands
        parts = [[] for _ in bands]
        for text, box in zip(texts, row.cells):
            if not text or box in nested:
                continue
            # Use the left edge for merged cells. Narrow border strips
            # can split a word, so assign them by their midpoint.
            x = min(box[0] + 7, (box[0] + box[2]) / 2)
            col = max(0, bisect_right(boundaries, x) - 1)
            # Village item numbers have their own narrow, unlabeled
            # ruling immediately before the village text (Hathras p. 2).
            if col in (order[2], order[6]) and (
                text.isdigit() or (parts[col + 1] and parts[col + 1][0].isdigit())
            ):
                col += 1
            parts[col].append(text)
        fields = [" ".join(parts[j]).strip() for j in order]
        for offset in (0, 4):
            end = offset + 3
            serial, block, gp = fields[offset:end]
            # A notification spanning the entire half-table can begin
            # in the serial or block column. Never carry that as a block.
            if not serial.replace(" ", "").isdigit() and serial:
                gp, serial = (serial + " " + gp).strip(), ""
            if len(block) > 35:
                gp, block = (block + " " + gp).strip(), ""
            if block in ("]]", "&", "-"):
                block = ""
            fields[offset:end] = [serial, block, gp]
        # A missing horizontal rule can pack two council names into
        # one cell. Require two serials and a repeated block on two lines.
        if result and fields[0] and not any(fields[1:3]) and result[-1][0]:
            blocks = result[-1][1].splitlines()
            names = result[-1][2].splitlines()
            if len(blocks) == len(names) == 2 and blocks[0] == blocks[1]:
                result[-1][1:3] = [blocks[0], names[0]]
                fields[1:3] = [blocks[1], names[1]]
        if not any(fields):
            continue
        if (
            not any(fields[:6])
            and result
            and "vf/klwpuk" in result[-1][6]
            and "vf/klwpuk" not in fields[6]
            and not fields[7]
        ):
            result[-1][6] += " " + fields[6]
        else:
            result.append(fields)
    return result, (bands, order)


def parse_pdf(pdf_path: Path, dist_hi: str) -> list[dict]:
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})", pdf_path.name)
    gdate = m_date.group(1) if m_date else ""
    records: list[dict] = []
    cur_old_blk = ""
    cur_new_blk = ""

    layout = None
    with pdfplumber.open(pdf_path) as pdf:
        for p_idx, pg in enumerate(pdf.pages):
            for tbl in pg.find_tables():
                rows, layout = aligned_rows(tbl, pdf_path.name, layout)
                for row in rows:
                    c1, c2, c3, c4, c5, c6, c7, c8 = row
                    if not any((c2, c3, c4, c6, c7, c8)):
                        continue
                    old_blk = decode_krutidev(c2) if c2 else cur_old_blk
                    new_blk = decode_krutidev(c6) if c6 else cur_new_blk
                    if c2:
                        cur_old_blk = old_blk
                    if c6:
                        cur_new_blk = new_blk
                    new_gp = decode_krutidev(c7)
                    villages = decode_krutidev(c8)
                    note = " ".join(
                        (decode_krutidev(c3), decode_krutidev(c4), new_gp, villages)
                    )
                    urban = bool(re.search(r"नगर\s*(?:पंचायत|पालिका|निगम|परिषद)", note))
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
                            "new_villages_hi": villages,
                            "is_urbanized_note": urban,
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
    manifest = pd.read_csv(RAW_DIR / "acquisition_manifest.csv")
    if not pdfs or {p.name for p in pdfs} != set(manifest.pdf_filename):
        raise ValueError("PDF inventory differs from acquisition manifest")
    all_rows: list[dict] = []
    pdfs_with_rows = 0
    workers = min(8, os.cpu_count() or 4)
    results: dict[str, list[dict]] = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {
            ex.submit(_parse_worker, (str(p), dist_map.get(p.name, ""))): p.name
            for p in pdfs
        }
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
        f"Parsed {len(df):,} rows from {pdfs_with_rows}/{len(pdfs)} PDFs "
        f"across {df['district_hi'].replace('', pd.NA).nunique()} district labels"
        f" -> {OUT_PARQUET}",
        flush=True,
    )
    if not df.empty:
        print(f"Municipal mentions: {df['is_urbanized_note'].sum():,}")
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
