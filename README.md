# Parcel Compare

Compare two parcel inventories on your computer. Get a JSON report that explains each match, flags conflicting areas and keeps every row when an identifier appears twice. The tool uses the Python standard library and makes no network requests.

## Try it

Use Python 3.10 or later. Download this repository, open a terminal in its directory and run the following command. On Windows you can replace `python` with `py -3`.

```sh
python parcel_compare.py source_a.csv source_b.csv
```

The two sample files are synthetic. Five distinct IDs produce one match and four cases for review.

| Parcel ID | Status | What happened |
| --- | --- | --- |
| DEMO:01:001 | `match` | 0.12 ha and 1,200 m² are equal. Spaces around colons differ. |
| DEMO:01:002 | `area_conflict` | The left table says 850 m². The right table says 860 m². |
| DEMO:01:003 | `duplicate` | Two left rows report 600 and 620 m². Both stay in the report. |
| DEMO:01:004 | `left_only` | Only the left table contains this ID. |
| DEMO:01:005 | `right_only` | Only the right table contains this ID. |

To save only cases for review, choose a **new** file name. The program refuses to overwrite an existing file.

```sh
python parcel_compare.py source_a.csv source_b.csv --review-only -o review.json
```

## Prepare your data

Each UTF-8 input can use commas, semicolons or tabs. A UTF-8 BOM is fine. Include these three headers in any order. Additional columns are ignored and excluded from the report.

```csv
parcel_id,area,unit
DEMO:01:001,0.12,ha
DEMO:01:002,850,m2
```

- **parcel_id** is text. Preserve leading zeros when exporting from a spreadsheet. The comparison trims spaces around the ID and each colon. Letter case and spaces within a component are significant.
- **area** is positive, with up to 15 digits before the decimal point and 12 after it. Use a decimal point or decimal comma. Quote a decimal comma in a comma-delimited file, for example `"0,12"`. Never use thousands separators. The value `1,200` as a single field means 1.2.
- **unit** accepts square metres (`m2`, `m²`, `sqm`), ares (`a`, `are`), hectares (`ha`) or square kilometres (`km2`, `km²`). The aliases `м2`, `м²`, `кв. м`, `сотка`, `сотки`, `соток`, `га` and `км²` work too.

## Read the report

`total_ids`, `needs_review` and `counts` describe all distinct normalized IDs. The `--review-only` flag filters the `results` array while keeping these totals. Counts with zero occurrences are omitted.

Each result contains a normalized ID, a status, a reason and the original fields from both sides. The `line` field identifies the last physical line of each CSV record, counting the header as line 1. The `area_m2` field is an exact decimal string. Even a small difference triggers a review. Duplicate IDs take precedence over other statuses, including when all areas agree.

This tool compares supplied records only. It cannot verify boundaries, ownership or the accuracy of either source. Both inputs and results must fit in memory. Keep real records and reports private.

## Automate a check

```sh
python parcel_compare.py source_a.csv source_b.csv --fail-on-review
```

Exit codes are 0 for a completed run, 1 for review items when `--fail-on-review` is set and 2 for an input, output or command-line error. Invalid data stops comparison before a report is written.

## Contribute a test case

Use invented IDs and measurements. Add a small fixture with `self.table(...)` in `test_parcel_compare.py`, call `compare` and assert the expected status and the original values. Run the tests from this directory.

```sh
python -m unittest -v
```

Please exclude real parcel identifiers, personal data and private files from issues and pull requests.

Released under the [MIT License](LICENSE).
