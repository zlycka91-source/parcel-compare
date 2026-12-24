"""Compare two local parcel inventories without guessing between duplicate IDs."""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path


FIELDS = ("parcel_id", "area", "unit")
# Power of ten by which to scale a measurement into square metres.
SCALE = {
    "m2": 0, "m²": 0, "sqm": 0, "м2": 0, "м²": 0, "кв. м": 0,
    "a": 2, "are": 2, "сотка": 2, "сотки": 2, "соток": 2,
    "ha": 4, "га": 4,
    "km2": 6, "km²": 6, "км²": 6,
}


def normalized_id(raw: str) -> str:
    """Keep case, leading zeros and interior spaces in each ID component."""
    parts = [part.strip() for part in raw.split(":")]
    if not all(parts):
        raise ValueError("empty parcel_id or empty component between colons")
    return ":".join(parts)


def square_metres(raw: str, unit: str) -> str:
    """Convert to an exact decimal string. Never round a discrepancy away."""
    shift = SCALE.get(unit.strip().casefold())
    if shift is None:
        raise ValueError(f"unsupported unit {unit!r}")
    number = raw.strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,12})?", number):
        raise ValueError(f"invalid area {raw!r} (use plain decimals without grouping)")
    value = Decimal(number)
    if value <= 0:
        raise ValueError("area must be positive")
    # Move the decimal point without relying on the caller's Decimal precision.
    sign, digits, exponent = value.as_tuple()
    result = Decimal((sign, digits, exponent + shift))
    integer, _, fraction = format(result, "f").partition(".")
    fraction = fraction.rstrip("0")
    return f"{integer}.{fraction}" if fraction else integer


def read_table(path: Path) -> dict[str, list[dict]]:
    """Accept comma, semicolon or tab headers and index all occurrences of an ID."""
    rows = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        first = stream.readline()
        candidates = []
        for delimiter in (",", ";", "\t"):
            header = [s.strip() for s in next(csv.reader([first], delimiter=delimiter))]
            if set(FIELDS).issubset(header):
                candidates.append((delimiter, header))
        if len(candidates) != 1:
            raise ValueError(f"{path.name}: expected headers parcel_id, area, unit")
        delimiter, header = candidates[0]
        if len(set(header)) != len(header) or "" in header:
            raise ValueError(f"{path.name}: duplicate or blank header")
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        try:
            for record in reader:
                if not record:
                    continue
                if len(record) != len(header):
                    raise ValueError(f"expected {len(header)} columns, got {len(record)}")
                values = dict(zip(header, record))
                key = normalized_id(values["parcel_id"])
                rows[key].append({
                    "line": reader.line_num + 1,
                    **{field: values[field] for field in FIELDS},
                    "area_m2": square_metres(values["area"], values["unit"]),
                })
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"{path.name}:{reader.line_num + 1}: {exc}") from exc
    return dict(rows)


def classify(left: list, right: list) -> tuple[str, str]:
    if len(left) > 1 or len(right) > 1:
        areas = {row["area_m2"] for row in left + right}
        detail = "conflicting areas" if len(areas) > 1 else "identical areas"
        return "duplicate", f"{len(left)} left and {len(right)} right rows with {detail}"
    if not left:
        return "right_only", "No row with this ID on the left"
    if not right:
        return "left_only", "No row with this ID on the right"
    a, b = left[0]["area_m2"], right[0]["area_m2"]
    if a != b:
        return "area_conflict", f"Same ID but {a} m² on the left and {b} m² on the right"
    return "match", f"Same normalized ID and area ({a} m²)"


def compare(left: dict, right: dict, *, review_only: bool = False) -> dict:
    counts = Counter()
    results = []
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key, []), right.get(key, [])
        status, reason = classify(a, b)
        counts[status] += 1
        if review_only and status == "match":
            continue
        results.append({
            "id": key, "status": status, "reason": reason, "left": a, "right": b,
        })
    return {
        "total_ids": counts.total(),
        "needs_review": counts.total() - counts["match"],
        "counts": dict(counts),
        "results": results,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path, help="first UTF-8 CSV file")
    parser.add_argument("right", type=Path, help="second UTF-8 CSV file")
    parser.add_argument("-o", "--output", type=Path, help="write a new UTF-8 JSON file")
    parser.add_argument("--review-only", action="store_true", help="omit matched details")
    parser.add_argument("--fail-on-review", action="store_true",
                        help="exit with status 1 if any IDs need review")
    args = parser.parse_args(argv)
    try:
        report = compare(read_table(args.left), read_table(args.right),
                         review_only=args.review_only)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as out:
                json.dump(report, out, indent=2, ensure_ascii=False)
                out.write("\n")
        else:
            print(json.dumps(report, indent=2))
    except (OSError, ValueError, csv.Error) as exc:
        print(f"parcel-compare: {exc}", file=sys.stderr)
        return 2
    return 1 if args.fail_on_review and report["needs_review"] else 0


if __name__ == "__main__":
    sys.exit(main())
