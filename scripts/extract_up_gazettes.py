#!/usr/bin/env python3
"""Extract 8-column Gram Panchayat reorganization tables from Uttar Pradesh
Extraordinary Gazette PDFs (Directorate of Panchayati Raj, 2020-2025).

The UP Gazette PDFs embed crisp vector tables in legacy Kruti Dev 010 font.
Decoding Kruti Dev 010 to Unicode Devanagari yields exact digital extraction
with zero OCR across all 44 downloaded district/block reorganization Gazettes.
"""

import os
import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import pdfplumber

REPO_ROOT = Path(__file__).resolve().parents[1]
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

# Standard Rajbhasha / CDAC Kruti Dev 010 -> Unicode Devanagari mapping.
# Hand-rolled only because no maintained offline PyPI library exists (checked
# pypi.org: unicodekruti 0.1.0 only wraps an external website).
_KD_ONE = [
    ("ñ", "॰"),
    ("Q+Z", "QZ+"),
    ("sas", "sa"),
    ("aa", "a"),
    (")Z", "र्द्ध"),
    ("ZZ", "Z"),
    ("‘", '"'),
    ("’", '"'),
    ("“", "'"),
    ("”", "'"),
    ("å", "०"),
    ("ƒ", "१"),
    ("„", "२"),
    ("…", "३"),
    ("†", "४"),
    ("‡", "५"),
    ("ˆ", "६"),
    ("‰", "७"),
    ("Š", "८"),
    ("‹", "९"),
    ("¶+", "फ़्"),
    ("d+", "क़"),
    ("[+k", "ख़"),
    ("[+", "ख़्"),
    ("x+", "ग़"),
    ("T+", "ज़्"),
    ("t+", "ज़"),
    ("M+", "ड़"),
    ("<+", "ढ़"),
    ("Q+", "फ़"),
    (";+", "य़"),
    ("j+", "ऱ"),
    ("u+", "ऩ"),
    ("Ùk", "त्त"),
    ("Ù", "त्त्"),
    ("ä", "क्त"),
    ("–", "दृ"),
    ("—", "कृ"),
    ("é", "न्न"),
    ("™", "न्न्"),
    ("=kk", "=k"),
    ("f=k", "f="),
    ("à", "ह्न"),
    ("á", "ह्य"),
    ("â", "हृ"),
    ("ã", "ह्म"),
    ("ºz", "ह्र"),
    ("º", "ह्"),
    ("í", "द्द"),
    ("{k", "क्ष"),
    ("{", "क्ष्"),
    ("=", "त्र"),
    ("«", "त्र्"),
    ("Nî", "छ्य"),
    ("Vî", "ट्य"),
    ("Bî", "ठ्य"),
    ("Mî", "ड्य"),
    ("<î", "ढ्य"),
    ("|", "द्य"),
    ("K", "ज्ञ"),
    ("}", "द्व"),
    ("J", "श्र"),
    ("Vª", "ट्र"),
    ("Mª", "ड्र"),
    ("<ªª", "ढ्र"),
    ("Nª", "छ्र"),
    ("Ø", "क्र"),
    ("Ý", "फ्र"),
    ("nzZ", "र्द्र"),
    ("æ", "द्र"),
    ("ç", "प्र"),
    ("Á", "प्र"),
    ("xz", "ग्र"),
    ("#", "रु"),
    (":", "रू"),
    ("v‚", "ऑ"),
    ("vks", "ओ"),
    ("vkS", "औ"),
    ("vk", "आ"),
    ("v", "अ"),
    ("b±", "ईं"),
    ("Ã", "ई"),
    ("bZ", "ई"),
    ("b", "इ"),
    ("m", "उ"),
    ("Å", "ऊ"),
    (",s", "ऐ"),
    (",", "ए"),
    ("_", "ऋ"),
    ("ô", "क्क"),
    ("d", "क"),
    ("Dk", "क"),
    ("D", "क्"),
    ("£", "र्f"),
    ("[k", "ख"),
    ("[", "ख्"),
    ("x", "ग"),
    ("Xk", "ग"),
    ("X", "ग्"),
    ("Ä", "घ"),
    ("?k", "घ"),
    ("?", "घ्"),
    ("³", "ङ"),
    ("p", "च"),
    ("Pk", "च"),
    ("P", "च्"),
    ("N", "छ"),
    ("t", "ज"),
    ("Tk", "ज"),
    ("T", "ज्"),
    (">", "झ"),
    ("÷", "झ्"),
    ("¥", "ञ"),
    ("ê", "ट्ट"),
    ("ë", "ट्ठ"),
    ("V", "ट"),
    ("B", "ठ"),
    ("ì", "ड्ड"),
    ("ï", "ड्ढ"),
    ("M+", "ड़"),
    ("<+", "ढ़"),
    ("M", "ड"),
    ("<", "ढ"),
    (".k", "ण"),
    (".", "ण्"),
    ("r", "त"),
    ("Rk", "त"),
    ("R", "त्"),
    ("Fk", "थ"),
    ("F", "थ्"),
    (")", "द्ध"),
    ("n", "द"),
    ("/k", "ध"),
    ("èk", "ध"),
    ("/", "ध्"),
    ("Ë", "ध्"),
    ("è", "ध्"),
    ("u", "न"),
    ("Uk", "न"),
    ("U", "न्"),
    ("i", "प"),
    ("Ik", "प"),
    ("I", "प्"),
    ("Q", "फ"),
    ("¶", "फ्"),
    ("c", "ब"),
    ("Ck", "ब"),
    ("C", "ब्"),
    ("Hk", "भ"),
    ("H", "भ्"),
    ("e", "म"),
    ("Ek", "म"),
    ("E", "म्"),
    (";", "य"),
    ("¸", "य्"),
    ("j", "र"),
    ("y", "ल"),
    ("Yk", "ल"),
    ("Y", "ल्"),
    ("G", "ळ"),
    ("o", "व"),
    ("Ok", "व"),
    ("O", "व्"),
    ("'k", "श"),
    ("'", "श्"),
    ('"k', "ष"),
    ('"', "ष्"),
    ("l", "स"),
    ("Lk", "स"),
    ("L", "स्"),
    ("g", "ह"),
    ("È", "ीं"),
    ("z", "्र"),
    ("Ì", "द्द"),
    ("Í", "ट्ट"),
    ("Î", "ट्ठ"),
    ("Ï", "ड्ड"),
    ("Ñ", "कृ"),
    ("Ò", "भ"),
    ("Ó", "्य"),
    ("Ô", "ड्ढ"),
    ("Ö", "झ्"),
    ("Ø", "क्र"),
    ("Ù", "त्त्"),
    ("Ük", "श"),
    ("Ü", "श्"),
    ("‚", "ॉ"),
    ("¨", "ो"),
    ("ks", "ो"),
    ("©", "ौ"),
    ("kS", "ौ"),
    ("k", "ा"),
    ("h", "ी"),
    ("q", "ु"),
    ("w", "ू"),
    ("`", "ृ"),
    ("s", "े"),
    ("¢", "े"),
    ("S", "ै"),
    ("a", "ं"),
    ("¡", "ँ"),
    ("¨", "ो"),
    ("©", "ौ"),
    ("W", "ॅ"),
    ("•", "·"),
    ("·", "·"),
    ("∙", "·"),
    ("·", "·"),
    ("~j", "्र"),
    ("~", "्"),
    ("\\", "?"),
    ("+", "़"),
    ("^", "‘"),
    ("*", "’"),
    ("Þ", "“"),
    ("ß", "”"),
    ("(", ";"),
    ("¼", "("),
    ("½", ")"),
    ("¿", "{"),
    ("À", "}"),
    ("¾", "="),
    ("A", "।"),
    ("-", "."),
    ("&", "-"),
    ("Œ", "œ"),
    ("]", ","),
    ("@", "/"),
    (" ", " "),
]

_MATRAS = set("ािीुूृेैोौ्ंँः")


def krutidev_to_unicode(text: str) -> str:
    if not text:
        return ""
    s = str(text)
    # Collapse spurious space inside matras introduced by PDF glyph spacing.
    s = re.sub(r"([a-zA-Z])\s+([ksShqw`a])", r"\1\2", s)
    for old, new in _KD_ONE:
        if old in s:
            s = s.replace(old, new)

    # Fix 'f' (ि chhoti i-matra) which precedes its consonant in Kruti Dev.
    chars = list(s)
    i = 0
    while i < len(chars):
        if chars[i] == "f" and i + 1 < len(chars):
            # Advance past consonant cluster (C + ् + C ...).
            j = i + 1
            while j + 2 < len(chars) and chars[j + 1] == "्":
                j += 2
            chars.pop(i)
            chars.insert(j, "ि")
            i = j + 1
        else:
            i += 1
    s = "".join(chars)

    # Fix 'Z' (रेफ र्) which follows its consonant+matra in Kruti Dev.
    while "Z" in s:
        idx = s.index("Z")
        j = idx - 1
        while j >= 0 and s[j] in _MATRAS:
            j -= 1
        while j - 2 >= 0 and s[j - 1] == "्":
            j -= 2
        j = max(0, j)
        s = s[:j] + "र्" + s[j:idx] + s[idx + 1 :]

    # Fix misplaced '्' + 'ा' -> remove halant (e.g., क् + ा -> क).
    s = s.replace("्ा", "")
    return " ".join(s.split())


def extract_district_from_manifest(manifest_path: Path) -> dict[str, str]:
    if not manifest_path.exists():
        return {}
    m = pd.read_csv(manifest_path)
    out: dict[str, str] = {}
    for r in m.itertuples(index=False):
        desc = str(getattr(r, "description", "") or "")
        # Try parenthetical district in Notification Number: 4/761-2020-4/93(मैनपुरी)-2014
        pm = re.search(r"\(([^()]{2,30})\)\s*[-/]?\s*20\d{2}", desc)
        if pm:
            out[str(r.pdf_filename)] = pm.group(1).strip()
            continue
        # Or "Subject: <DIST> के विकास खण्ड"
        sm = re.search(r"Subject:\s*([^\n]+?)\s+के\s+विकास\s+खण्ड", desc)
        if sm:
            out[str(r.pdf_filename)] = sm.group(1).strip()
    return out


def is_header_row(row: list[str]) -> bool:
    joined = " ".join(c or "" for c in row)
    if re.search(r"iwoZ dh fLFkfr|la'kksf/kr fLFkfr|fodkl|xzke iapk;r dk", joined):
        return True
    stripped = [re.sub(r"\s+", "", c or "") for c in row]
    if stripped[:4] == ["1", "2", "3", "4"]:
        return True
    return False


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
                    # Pad to 8 columns if a merged urbanization cell reduced columns to 7.
                    while len(row) < 8:
                        row.append("")
                    c1, c2, c3, c4, c5, c6, c7, c8 = row[:8]
                    if not any((c2, c3, c4, c6, c7, c8)):
                        continue
                    old_blk = krutidev_to_unicode(c2) if c2 else cur_old_blk
                    new_blk = krutidev_to_unicode(c6) if c6 else cur_new_blk
                    if c2:
                        cur_old_blk = old_blk
                    if c6:
                        cur_new_blk = new_blk
                    new_gp = krutidev_to_unicode(c7)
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
                            "old_gp_name_hi": krutidev_to_unicode(c3),
                            "old_villages_hi": krutidev_to_unicode(c4),
                            "new_sl_no": re.sub(r"[^0-9]", "", c5),
                            "new_block_hi": new_blk,
                            "new_gp_name_hi": new_gp,
                            "new_villages_hi": krutidev_to_unicode(c8),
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
            .head(10)
            .to_string(index=False)
        )


if __name__ == "__main__":
    main()
