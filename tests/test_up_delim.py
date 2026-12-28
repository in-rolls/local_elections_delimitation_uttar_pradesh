from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
PARQUET_PATH = REPO_ROOT / "data" / "release" / "up_gp_delimitation.parquet"
MANIFEST_PATH = REPO_ROOT / "data" / "raw" / "gazettes" / "acquisition_manifest.csv"


def test_up_delimitation_invariants() -> None:
    assert PARQUET_PATH.exists()
    assert MANIFEST_PATH.exists()

    df = pd.read_parquet(PARQUET_PATH)
    assert len(df) >= 500
    assert df["district_hi"].replace("", pd.NA).nunique() >= 25
    assert (df["old_gp_name_hi"].fillna("").str.strip() != "").sum() >= 400
    assert df["is_urbanized_note"].sum() >= 10


def test_printed_columns_and_wrapped_notes():
    rows = pd.read_parquet(PARQUET_PATH)
    assert not rows.new_block_hi.str.fullmatch(r"[0-9]+").any()
    hathras = rows[rows.source_pdf.str.endswith("415338.pdf") & (rows.page == 2)]
    third = hathras[hathras.old_sl_no == "3"].iloc[0]
    assert third.old_block_hi == third.new_block_hi == "हाथरस"
    assert third.old_villages_hi.endswith(third.old_gp_name_hi)
    assert third.new_sl_no == "1"
    lucknow = rows[rows.source_pdf.str.endswith("5541098.pdf") & (rows.page == 2)]
    assert lucknow.is_urbanized_note.sum() >= 9
    fourth = lucknow[lucknow.old_sl_no == "4"].iloc[0]
    assert fourth.is_urbanized_note
    assert "नगर निगम" in fourth.new_gp_name_hi


def test_twins_and_block_first_layout():
    rows = pd.read_parquet(PARQUET_PATH)
    csv = pd.read_csv(
        PARQUET_PATH.with_suffix(".csv"), dtype=str, keep_default_na=False
    )
    pd.testing.assert_frame_equal(rows.astype(str), csv, check_dtype=False)
    assert rows.district_hi.ne("").all()
    kannauj = rows[rows.source_pdf.str.endswith("167033.pdf")].iloc[0]
    assert kannauj.old_sl_no == kannauj.new_sl_no == "1"
    assert kannauj.old_block_hi == kannauj.new_block_hi != ""


def test_aligarh_shifted_rules_and_vertical_merge():
    rows = pd.read_parquet(PARQUET_PATH)
    shifted = rows[rows.source_pdf.str.endswith("397984.pdf") & (rows.page == 3)]
    pair = shifted[shifted.new_sl_no.isin(["32", "33"])]
    assert pair.new_block_hi.tolist() == ["लोधा", "लोधा"]
    assert pair.new_gp_name_hi.tolist() == ["मनोहरपुर कायस्थ", "समस्तपुर कीरत"]
    merged = rows[rows.source_pdf.str.endswith("025644.pdf") & (rows.page == 4)]
    pair = merged[merged.old_sl_no.isin(["61", "62"])]
    assert pair.old_gp_name_hi.tolist() == pair.new_gp_name_hi.tolist()


def test_nested_note_is_read_once():
    rows = pd.read_parquet(PARQUET_PATH)
    page = rows[rows.source_pdf.str.endswith("493897.pdf") & (rows.page == 4)]
    note = page[page.old_sl_no == "58"].new_gp_name_hi.item()
    assert note.count("58") == 1
    assert note.count("अधिसूचना") == 1


def test_shifted_village_number():
    rows = pd.read_parquet(PARQUET_PATH)
    page = rows[rows.source_pdf.str.endswith("415338.pdf") & (rows.page == 13)]
    row = page[page.old_sl_no == "156"].iloc[0]
    assert row.new_gp_name_hi == row.old_gp_name_hi
    assert row.new_villages_hi == row.old_villages_hi
