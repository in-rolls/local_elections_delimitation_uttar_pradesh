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
