# Uttar Pradesh Gram Panchayat Delimitation (2020–2025)

Official Uttar Pradesh Extraordinary Gazette notifications from the
**Directorate of Panchayati Raj** (2020–2025) recording 8-column pre/post Gram
Panchayat reorganizations (`पूर्व की स्थिति` → `संशोधित स्थिति`), including
revenue-village lists and municipal urbanization transfers, archived on
`archive.org`.

## Release Data

| File | Description |
| --- | --- |
| [`data/release/up_gp_delimitation.parquet`](data/release/up_gp_delimitation.parquet) | 8-column pre/post GP reorganization table decoded from legacy Kruti Dev 010 to Unicode Devanagari (zero OCR) |
| [`data/release/up_gp_delimitation.csv`](data/release/up_gp_delimitation.csv) | UTF-8 CSV twin |
| [`data/raw/gazettes/acquisition_manifest.csv`](data/raw/gazettes/acquisition_manifest.csv) | Source URLs, dates, and sizes for all 44 downloaded UP Gazette PDFs |

## Reproduce & Test

```bash
python3 scripts/download_gazettes.py
python3 scripts/extract_up_gazettes.py
pytest -q
```
