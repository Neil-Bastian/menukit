"""Validate a MenuKit menu file.

    python scripts/validate.py FILE --stage draft|translated|approved

Exit code 0 = no errors, 1 = errors. Warnings print but do not fail.

jsonschema checks the shape (schema/menu.schema.json). If the shape is wrong,
only SHAPE errors are returned. Plain Python checks everything else.
"""

import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import jsonschema

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "menu.schema.json"
STAGES = ("draft", "translated", "approved")

# Arabic-Indic (U+0660..) and Extended Arabic-Indic (U+06F0..) digits, and the
# Arabic decimal separator (U+066B), mapped to ASCII.
_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_DIGITS[ord("٫")] = "."
_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")

_schema_validator = None


def _validator():
    global _schema_validator
    if _schema_validator is None:
        with open(SCHEMA_PATH, encoding="utf-8") as f:
            _schema_validator = jsonschema.Draft202012Validator(json.load(f))
    return _schema_validator


def _path(parts):
    """['items', 2, 'prices', 0] -> 'items[2].prices[0]'"""
    out = ""
    for part in parts:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "(top level)"


def _item_where(index, item):
    return f"items[{index}] ({item['id']})"


def _blank(text):
    return text is None or text.strip() == ""


def _to_decimal(amount):
    # str() of a float is its shortest round-trip form, e.g. 22.5 -> "22.5".
    return amount if isinstance(amount, Decimal) else Decimal(str(amount))


def parse_printed(as_printed):
    """Return the one number in as_printed as a Decimal, or None if there is
    not exactly one readable number ("18", "22.50", "8/-", "AED 18", "١٨٫٥٠")."""
    if as_printed is None:
        return None
    numbers = _NUMBER.findall(as_printed.translate(_DIGITS))
    if len(numbers) != 1:
        return None
    return Decimal(numbers[0])


def _shape_errors(menu):
    errors = []
    for err in sorted(_validator().iter_errors(menu), key=lambda e: list(map(str, e.absolute_path))):
        errors.append(f"SHAPE at {_path(err.absolute_path)}: {err.message}")
    return errors


def _id_errors(menu):
    errors = []
    for list_name in ("categories", "items"):
        seen = {}
        for i, entry in enumerate(menu[list_name]):
            if entry["id"] in seen:
                errors.append(
                    f"DUPLICATE_ID at {list_name}[{i}]: id '{entry['id']}' "
                    f"is already used by {list_name}[{seen[entry['id']]}]"
                )
            else:
                seen[entry["id"]] = i
    category_ids = {c["id"] for c in menu["categories"]}
    for i, item in enumerate(menu["items"]):
        if item["category_id"] not in category_ids:
            errors.append(
                f"UNKNOWN_CATEGORY at {_item_where(i, item)}.category_id: "
                f"'{item['category_id']}' is not a category id"
            )
    return errors


def _price_checks(menu, stage):
    errors, warnings = [], []
    for i, item in enumerate(menu["items"]):
        for p, price in enumerate(item["prices"]):
            where = f"{_item_where(i, item)}.prices[{p}]"
            amount, printed = price["amount"], price["as_printed"]

            if amount is None:
                if printed is None:
                    msg = f"MISSING_PRICE at {where}: amount and as_printed are null"
                    (errors if stage == "approved" else warnings).append(msg)
                else:
                    errors.append(f"PRICE_MISMATCH at {where}: as_printed is {printed!r} but amount is null")
                continue

            value = _to_decimal(amount)
            if not value.is_finite() or value <= 0:
                errors.append(f"BAD_PRICE at {where}: amount {amount} must be greater than 0")
            elif value != value.quantize(Decimal("0.01")):
                errors.append(f"BAD_PRICE at {where}: amount {amount} has more than 2 decimals")

            read = parse_printed(printed)
            if read is None:
                errors.append(f"PRICE_MISMATCH at {where}: no single readable number in as_printed {printed!r}")
            elif not value.is_finite() or read != value:
                errors.append(f"PRICE_MISMATCH at {where}: amount {amount} but as_printed {printed!r} reads {read}")
    return errors, warnings


def _arabic_errors(menu):
    pairs = [("cafe", menu["cafe"], "name")]
    pairs += [(f"categories[{i}] ({c['id']})", c, "name") for i, c in enumerate(menu["categories"])]
    for i, item in enumerate(menu["items"]):
        where = _item_where(i, item)
        pairs += [(where, item, "name"), (where, item, "description")]
        pairs += [(f"{where}.prices[{p}]", price, "size") for p, price in enumerate(item["prices"])]

    errors = []
    for where, obj, field in pairs:
        if not _blank(obj[f"{field}_en"]) and _blank(obj[f"{field}_ar"]):
            errors.append(
                f"MISSING_ARABIC at {where}.{field}_ar: "
                f"{field}_en is {obj[f'{field}_en']!r} but {field}_ar is {obj[f'{field}_ar']!r}"
            )
    return errors


def _allergen_errors(menu):
    return [
        f"ALLERGENS_UNCONFIRMED at {_item_where(i, item)}.allergens_status: "
        f"still 'suspected', the owner must confirm (even 'none')"
        for i, item in enumerate(menu["items"])
        if item["allergens_status"] != "owner_confirmed"
    ]


def validate(menu: dict, stage: str) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a menu at the given stage."""
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {', '.join(STAGES)}, not {stage!r}")

    shape = _shape_errors(menu)
    if shape:
        return shape, []

    errors = _id_errors(menu)
    price_errors, warnings = _price_checks(menu, stage)
    errors += price_errors
    if stage in ("translated", "approved"):
        errors += _arabic_errors(menu)
    if stage == "approved":
        errors += _allergen_errors(menu)
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a MenuKit menu JSON file.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--stage", required=True, choices=STAGES)
    args = parser.parse_args(argv)

    # The validator's own output contains Arabic; don't let a non-UTF-8 console crash it.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        with open(args.file, encoding="utf-8") as f:
            menu = json.load(f, parse_float=Decimal)  # exact decimals, never float
    except (OSError, json.JSONDecodeError) as exc:
        print(f"SHAPE at (file): cannot read {args.file} as JSON: {exc}")
        return 1

    errors, warnings = validate(menu, args.stage)
    for label, messages in (("error", errors), ("warning", warnings)):
        if messages:
            print(f"{len(messages)} {label}(s):")
            for msg in messages:
                print(f"  {msg}")
    print(f"{args.file} --stage {args.stage}: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
