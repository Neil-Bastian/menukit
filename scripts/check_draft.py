"""Flag likely Reader mistakes in a menu file that validate.py cannot call errors.

    python scripts/check_draft.py FILE

Run it after validate.py passes. Every message is a WARNING for a human to check
against the photo: the menu may really be printed that way. Always exits 0
unless the file cannot be read (exit 1).

  ADDON_AS_ITEM  an item looks like an add-on ("+5 oat milk", "Add extra shot")
  SIZE_ORDER     a bigger size is cheaper than a smaller one (prices may have
                 swapped columns)
"""

import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

# Size words, smallest first. A row is only checked if every size is in one list.
SIZE_LADDERS = (
    ("small", "medium", "large"),
    ("regular", "large"),
    ("single", "double"),
)
_ADDON_NAME = re.compile(r"^\s*(\+|add\b|extra\b)", re.IGNORECASE)


def _item_where(index, item):
    return f"items[{index}] ({item['id']})"


def _addon_warnings(index, item):
    name = item["name_en"] or ""
    printed_plus = any((p["as_printed"] or "").lstrip().startswith("+") for p in item["prices"])
    if _ADDON_NAME.match(name) or printed_plus:
        return [
            f"ADDON_AS_ITEM at {_item_where(index, item)}: {name!r} looks like an add-on. "
            f"Add-ons belong in the description of the item they go with"
        ]
    return []


def _size_warnings(index, item):
    sizes = [(p["size_en"] or "").strip().lower() for p in item["prices"]]
    if len(sizes) < 2:
        return []
    for ladder in SIZE_LADDERS:
        if all(s in ladder for s in sizes):
            break
    else:
        return []  # unknown size names: nothing to compare
    known = [(ladder.index(s), p) for s, p in zip(sizes, item["prices"]) if p["amount"] is not None]
    known.sort(key=lambda pair: pair[0])
    warnings = []
    for (_, smaller), (_, bigger) in zip(known, known[1:]):
        if Decimal(str(bigger["amount"])) < Decimal(str(smaller["amount"])):
            warnings.append(
                f"SIZE_ORDER at {_item_where(index, item)}: {bigger['size_en']} "
                f"({bigger['as_printed']}) is cheaper than {smaller['size_en']} "
                f"({smaller['as_printed']}). Check the price columns"
            )
    return warnings


def check_draft(menu: dict) -> list[str]:
    """Return warnings for a menu that already passes validate.py."""
    warnings = []
    for i, item in enumerate(menu["items"]):
        warnings += _addon_warnings(i, item)
        warnings += _size_warnings(i, item)
    return warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Flag likely Reader mistakes.")
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        with open(args.file, encoding="utf-8") as f:
            menu = json.load(f, parse_float=Decimal)
        warnings = check_draft(menu)
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"cannot check {args.file}: {exc!r}. Run validate.py first.")
        return 1

    for msg in warnings:
        print(f"  {msg}")
    print(f"{args.file}: {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
