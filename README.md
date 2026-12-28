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

## Reading the tables

The two sides of a printed row need not describe the same council. The
14,397 rows from 43 PDFs include continuations, village lists and merged
notes. The remaining notice is a cancellation without a comparison table.
The manifest covers 2020 and 2025. District labels include English and
Hindi variants. Neither row counts nor distinct labels measure coverage.

The extractor maps the numbered headings to eight fields, omitting the
additional Nyaya Panchayat column where present. It retains village list
numbers and carries block labels within a PDF. For example, Hathras page 2
serial 3 shows शहजादपुर in हाथरस on both sides, with revised serial 1.
A notice spanning multiple cells may appear in the council field.
`is_urbanized_note` flags 516 rows mentioning municipal bodies on either
side. Check the PDF and surrounding rows before classifying any transfer.
Broken words, shifted rules and legacy encoding can still affect the text.

## Reproduce & Test

Make `legacy_devanagari` importable or check out
[in-rolls/legacy_devanagari](https://github.com/in-rolls/legacy_devanagari)
alongside this repository. With the 44 manifest PDFs already present,
skip the download step.

```bash
python3 scripts/download_gazettes.py
python3 scripts/extract_up_gazettes.py
pytest -q
```
