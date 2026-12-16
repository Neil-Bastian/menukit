"""Tests for scripts/validate.py. Each case changes a copy of a valid sample."""

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "validate.py"
SCHEMA = ROOT / "schema" / "menu.schema.json"
SAMPLE_DIR = ROOT / "samples" / "sample-cafe"
DRAFT = SAMPLE_DIR / "1-draft.json"
TRANSLATED = SAMPLE_DIR / "2-translated.json"

CODES = {
    "SHAPE", "DUPLICATE_ID", "UNKNOWN_CATEGORY", "BAD_PRICE", "PRICE_MISMATCH",
    "MISSING_ARABIC", "MISSING_PRICE", "ALLERGENS_UNCONFIRMED",
}


def _load_validate():
    spec = importlib.util.spec_from_file_location("validate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate


def run(menu, stage):
    errors, warnings = _load_validate()(menu, stage)
    for msg in errors + warnings:
        assert msg.split(maxsplit=1)[0].rstrip(":") in CODES, f"message without a code: {msg!r}"
    return errors, warnings


def codes(messages):
    return [m.split(maxsplit=1)[0].rstrip(":") for m in messages]


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def draft():
    return copy.deepcopy(load(DRAFT))


@pytest.fixture
def translated():
    return copy.deepcopy(load(TRANSLATED))


def item(menu, item_id):
    return next(i for i in menu["items"] if i["id"] == item_id)


# --- the sample files themselves -------------------------------------------

def test_schema_is_a_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(load(SCHEMA))


def test_draft_has_every_arabic_field_null(draft):
    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key.endswith("_ar"):
                    assert value is None, key
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(draft)


def test_translated_differs_from_draft_only_in_arabic_fields(draft, translated):
    def strip_ar(node):
        if isinstance(node, dict):
            return {k: (None if k.endswith("_ar") else strip_ar(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [strip_ar(v) for v in node]
        return node
    assert strip_ar(translated) == strip_ar(draft)


def test_date_cake_price_is_unknown_not_invented(translated):
    assert item(translated, "date-cake")["prices"] == [
        {"size_en": None, "size_ar": None, "amount": None, "as_printed": None}
    ]


# --- cases 1 and 2: the valid samples ---------------------------------------

def test_01_draft_sample_stage_draft(draft):
    errors, warnings = run(draft, "draft")
    assert errors == []
    assert codes(warnings) == ["MISSING_PRICE"]
    assert "date-cake" in warnings[0]


def test_02_translated_sample_stage_translated(translated):
    errors, warnings = run(translated, "translated")
    assert errors == []
    assert codes(warnings) == ["MISSING_PRICE"]
    assert "date-cake" in warnings[0]


# --- cases 3 to 5: shape -----------------------------------------------------

def test_03_missing_currency_is_shape(translated):
    del translated["currency"]
    errors, _ = run(translated, "translated")
    assert "SHAPE" in codes(errors)


def test_04_unknown_key_on_item_is_shape(translated):
    item(translated, "karak-chai")["spicy"] = True
    errors, _ = run(translated, "translated")
    assert "SHAPE" in codes(errors)
    assert any("spicy" in e for e in errors)


def test_05_unknown_allergen_code_is_shape(translated):
    item(translated, "spanish-latte")["allergens"] = ["dairy"]
    errors, _ = run(translated, "translated")
    assert "SHAPE" in codes(errors)


def test_shape_error_skips_all_other_checks(translated):
    del translated["currency"]
    translated["items"][1]["id"] = translated["items"][0]["id"]  # also a duplicate
    translated["items"][0]["prices"][0]["amount"] = 0            # also a bad price
    errors, warnings = run(translated, "approved")
    assert set(codes(errors)) == {"SHAPE"}
    assert warnings == []


# --- cases 6 and 7: ids and links -------------------------------------------

def test_06_two_items_share_an_id(translated):
    item(translated, "karak-chai")["id"] = "spanish-latte"
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["DUPLICATE_ID"]
    assert "spanish-latte" in errors[0]


def test_two_categories_share_an_id(translated):
    translated["categories"][1]["id"] = "hot-drinks"
    item(translated, "halloumi-croissant")["category_id"] = "hot-drinks"
    item(translated, "date-cake")["category_id"] = "hot-drinks"
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["DUPLICATE_ID"]


def test_07_category_that_does_not_exist(translated):
    item(translated, "date-cake")["category_id"] = "desserts"
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["UNKNOWN_CATEGORY"]
    assert "desserts" in errors[0] and "date-cake" in errors[0]


# --- cases 8 to 10: prices ---------------------------------------------------

@pytest.mark.parametrize("amount", [0, 18.555])
def test_08_bad_amount(translated, amount):
    item(translated, "spanish-latte")["prices"][0]["amount"] = amount
    errors, _ = run(translated, "translated")
    assert "BAD_PRICE" in codes(errors)
    assert any(c == "BAD_PRICE" and "spanish-latte" in e for c, e in zip(codes(errors), errors))


def test_negative_amount_is_bad_price(translated):
    item(translated, "karak-chai")["prices"][0].update(amount=-8, as_printed="-8")
    errors, _ = run(translated, "translated")
    assert "BAD_PRICE" in codes(errors)


def test_09_amount_does_not_match_as_printed(translated):
    item(translated, "spanish-latte")["prices"][0].update(amount=81, as_printed="18")
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["PRICE_MISMATCH"]
    assert "spanish-latte" in errors[0]


def test_10_arabic_digits_match(translated):
    item(translated, "spanish-latte")["prices"][0].update(amount=18.5, as_printed="١٨٫٥٠")
    errors, _ = run(translated, "translated")
    assert errors == []


@pytest.mark.parametrize("amount, as_printed", [
    (18, "18"),
    (22.5, "22.50"),
    (8, "8/-"),
    (18, "AED 18"),
    (18.5, "١٨٫٥٠"),
    (18, "١٨"),
])
def test_every_printed_form_parses(translated, amount, as_printed):
    item(translated, "karak-chai")["prices"][0].update(amount=amount, as_printed=as_printed)
    errors, _ = run(translated, "translated")
    assert errors == []


@pytest.mark.parametrize("as_printed", ["free", "", "(smudged)", None])
def test_amount_without_readable_number_is_mismatch(translated, as_printed):
    item(translated, "karak-chai")["prices"][0].update(amount=8, as_printed=as_printed)
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["PRICE_MISMATCH"]


def test_printed_price_without_amount_is_mismatch(translated):
    item(translated, "karak-chai")["prices"][0].update(amount=None, as_printed="8/-")
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["PRICE_MISMATCH"]


def test_price_comparison_uses_decimal_not_float(translated):
    # 0.1 + 0.2 as a float is 0.30000000000000004: still has more than 2 decimals.
    item(translated, "karak-chai")["prices"][0].update(amount=0.1 + 0.2, as_printed="0.30")
    errors, _ = run(translated, "translated")
    assert "BAD_PRICE" in codes(errors)


# --- cases 11 and 12: Arabic --------------------------------------------------

def test_11_null_arabic_name_translated_stage(translated):
    item(translated, "halloumi-croissant")["name_ar"] = None
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["MISSING_ARABIC"]
    assert "halloumi-croissant" in errors[0] and "name_ar" in errors[0]


def test_11_null_arabic_name_draft_stage(translated):
    item(translated, "halloumi-croissant")["name_ar"] = None
    errors, _ = run(translated, "draft")
    assert errors == []


def test_12_blank_arabic_name_translated_stage(translated):
    item(translated, "halloumi-croissant")["name_ar"] = "   "
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["MISSING_ARABIC"]


@pytest.mark.parametrize("where", ["cafe", "category", "description", "size"])
def test_missing_arabic_everywhere(translated, where):
    if where == "cafe":
        translated["cafe"]["name_ar"] = None
    elif where == "category":
        translated["categories"][0]["name_ar"] = None
    elif where == "description":
        item(translated, "spanish-latte")["description_ar"] = None
    else:
        item(translated, "spanish-latte")["prices"][1]["size_ar"] = None
    errors, _ = run(translated, "translated")
    assert codes(errors) == ["MISSING_ARABIC"]


def test_draft_sample_fails_translated_stage(draft):
    errors, _ = run(draft, "translated")
    assert errors and set(codes(errors)) == {"MISSING_ARABIC"}


# --- cases 13 and 14: approved -----------------------------------------------

def test_13_translated_sample_stage_approved(translated):
    errors, warnings = run(translated, "approved")
    assert sorted(set(codes(errors))) == ["ALLERGENS_UNCONFIRMED", "MISSING_PRICE"]
    assert codes(errors).count("MISSING_PRICE") == 1
    assert codes(errors).count("ALLERGENS_UNCONFIRMED") == len(translated["items"])
    assert warnings == []


def test_14_complete_menu_stage_approved(translated):
    # Test-only value. The real Date Cake price is unknown and stays null in the samples.
    item(translated, "date-cake")["prices"][0].update(amount=15, as_printed="15")
    for it in translated["items"]:
        it["allergens_status"] = "owner_confirmed"
    errors, warnings = run(translated, "approved")
    assert errors == []
    assert warnings == []


def test_unknown_stage_is_rejected(translated):
    with pytest.raises(ValueError):
        _load_validate()(translated, "published")


# --- command line ------------------------------------------------------------

def cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, encoding="utf-8",
    )


def test_cli_valid_file_exits_0():
    result = cli(str(TRANSLATED), "--stage", "translated")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "MISSING_PRICE" in result.stdout


def test_cli_errors_exit_1():
    result = cli(str(TRANSLATED), "--stage", "approved")
    assert result.returncode == 1
    assert "ALLERGENS_UNCONFIRMED" in result.stdout


def test_cli_broken_file_exits_1(tmp_path, translated):
    del translated["currency"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(translated, ensure_ascii=False), encoding="utf-8")
    result = cli(str(bad), "--stage", "draft")
    assert result.returncode == 1
    assert "SHAPE" in result.stdout
