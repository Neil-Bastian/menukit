"""Reader cases from PLAN.md "Likely to break".

Each test is a menu row as the Reader might write it. A correct reading must pass
validate.py --stage draft and check_draft.py with no warnings. A wrong reading must
be caught by one of them, or the test says why Python cannot catch it.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "reader.md"
CHECK_SCRIPT = ROOT / "scripts" / "check_draft.py"
DRAFT_SAMPLE = ROOT / "samples" / "sample-cafe" / "1-draft.json"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validate = _load("validate").validate
check_draft = _load("check_draft").check_draft


def price(amount, as_printed, size_en=None, size_ar=None):
    return {"size_en": size_en, "size_ar": size_ar, "amount": amount, "as_printed": as_printed}


def menu_item(item_id, name_en, prices, description_en=None, name_ar=None):
    return {
        "id": item_id, "category_id": "drinks",
        "name_en": name_en, "name_ar": name_ar,
        "description_en": description_en, "description_ar": None,
        "prices": prices, "allergens": [], "allergens_status": "suspected",
    }


def menu(*items):
    return {
        "schema_version": 1,
        "cafe": {"slug": "test-cafe", "name_en": "Test Cafe", "name_ar": None},
        "currency": "AED",
        "categories": [{"id": "drinks", "name_en": "Drinks", "name_ar": None}],
        "items": list(items),
    }


def codes(messages):
    return [m.split(maxsplit=1)[0] for m in messages]


def check(m):
    """(validator error codes, check_draft warning codes) at the draft stage."""
    errors, _ = validate(m, "draft")
    return codes(errors), codes(check_draft(m))


# --- two or more sizes in one row -------------------------------------------

def test_two_sizes_read_correctly():
    m = menu(menu_item("latte", "Latte", [price(18, "18", "Small"), price(22.5, "22.50", "Large")]))
    assert check(m) == ([], [])


def test_two_sizes_swapped_columns_is_flagged():
    # Valid JSON, valid prices: only the size order gives it away.
    m = menu(menu_item("latte", "Latte", [price(22.5, "22.50", "Small"), price(18, "18", "Large")]))
    assert check(m) == ([], ["SIZE_ORDER"])


def test_three_sizes_middle_swapped_is_flagged():
    m = menu(menu_item("latte", "Latte", [
        price(16, "16", "Small"), price(24, "24", "Medium"), price(20, "20", "Large"),
    ]))
    assert check(m) == ([], ["SIZE_ORDER"])


def test_sizes_printed_large_first_are_not_flagged():
    m = menu(menu_item("latte", "Latte", [price(22.5, "22.50", "Large"), price(18, "18", "Small")]))
    assert check(m) == ([], [])


def test_same_price_for_two_sizes_is_not_flagged():
    m = menu(menu_item("tea", "Tea", [price(8, "8", "Regular"), price(8, "8", "Large")]))
    assert check(m) == ([], [])


def test_one_unreadable_size_price_is_a_warning_not_a_guess():
    m = menu(menu_item("latte", "Latte", [price(18, "18", "Small"), price(None, None, "Large")]))
    errors, warnings = validate(m, "draft")
    assert errors == [] and codes(warnings) == ["MISSING_PRICE"]
    assert check_draft(m) == []


def test_unknown_size_names_are_not_compared():
    m = menu(menu_item("juice", "Juice", [price(25, "25", "Jar"), price(15, "15", "Cup")]))
    assert check(m) == ([], [])


def test_swapped_prices_without_sizes_cannot_be_caught():
    # "18 / 22.50" read as one-size 22.50: Python has nothing to compare against.
    # The Checker (M3) and the owner's sign-off (M4) must catch this.
    m = menu(menu_item("latte", "Latte", [price(22.5, "22.50")]))
    assert check(m) == ([], [])


# --- Arabic digits and suffixes ---------------------------------------------

@pytest.mark.parametrize("amount, as_printed", [
    (18.5, "١٨٫٥٠"),
    (18, "١٨"),
    (18, "18/-"),
    (18, "١٨/-"),
    (18, "AED 18"),
    (18.5, "۱۸٫۵۰"),  # Extended Arabic-Indic digits (Persian/Urdu fonts)
])
def test_arabic_digits_and_suffixes_pass(amount, as_printed):
    m = menu(menu_item("karak", "Karak", [price(amount, as_printed)]))
    assert check(m) == ([], [])


@pytest.mark.parametrize("amount, as_printed", [
    (1850, "١٨٫٥٠"),  # decimal mark dropped
    (185, "١٨٫٥٠"),
    (81, "18/-"),    # digits reversed in right-to-left text
    (18, "١٨/٥"),    # two numbers: unclear, must not be guessed
])
def test_misread_arabic_digits_or_suffix_is_price_mismatch(amount, as_printed):
    m = menu(menu_item("karak", "Karak", [price(amount, as_printed)]))
    assert check(m)[0] == ["PRICE_MISMATCH"]


def test_suffix_dropped_from_as_printed_cannot_be_caught():
    # Reader wrote "18" instead of "18/-". Same number, so nothing breaks; only
    # the exact copy is lost. Documented here, not an error.
    m = menu(menu_item("karak", "Karak", [price(18, "18")]))
    assert check(m) == ([], [])


# --- add-ons read as separate items -----------------------------------------

@pytest.mark.parametrize("name_en, as_printed", [
    ("+5 Oat Milk", "5"),
    ("Oat Milk", "+5"),
    ("Add Extra Shot", "3"),
    ("Extra Cheese", "4"),
    ("add syrup", "2"),
])
def test_addon_as_item_is_flagged(name_en, as_printed):
    m = menu(
        menu_item("latte", "Latte", [price(18, "18")]),
        menu_item("addon", name_en, [price(int(as_printed.lstrip("+")), as_printed)]),
    )
    assert check(m) == ([], ["ADDON_AS_ITEM"])


def test_addon_in_description_is_correct():
    m = menu(menu_item("latte", "Latte", [price(18, "18")], description_en="Add oat milk +5"))
    assert check(m) == ([], [])


@pytest.mark.parametrize("name_en", ["Additional Cookie", "Extravaganza Shake", "Saffron Latte"])
def test_ordinary_names_are_not_addons(name_en):
    m = menu(menu_item("thing", name_en, [price(12, "12")]))
    assert check(m) == ([], [])


# --- printed Arabic is copied, not translated --------------------------------

def test_printed_arabic_copied_passes_draft():
    m = menu(menu_item("karak", "Karak Chai", [price(8, "8/-")], name_ar="كرك"))
    assert check(m) == ([], [])


# --- sample file, CLI and the agent file -------------------------------------

def test_sample_draft_has_no_reader_warnings():
    with open(DRAFT_SAMPLE, encoding="utf-8") as f:
        assert check_draft(json.load(f)) == []


def test_cli_prints_warning_and_exits_0(tmp_path):
    m = menu(menu_item("latte", "Latte", [price(22.5, "22.50", "Small"), price(18, "18", "Large")]))
    path = tmp_path / "1-draft.json"
    path.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CHECK_SCRIPT), str(path)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert result.returncode == 0
    assert "SIZE_ORDER" in result.stdout and "1 warning(s)" in result.stdout


def test_cli_unreadable_file_exits_1(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    result = subprocess.run([sys.executable, str(CHECK_SCRIPT), str(path)], capture_output=True, text=True)
    assert result.returncode == 1


def test_reader_agent_can_only_read_and_write():
    text = AGENT.read_text(encoding="utf-8")
    front = text.split("---")[1]
    assert "name: reader" in front
    tools = next(line for line in front.splitlines() if line.startswith("tools:"))
    assert {t.strip() for t in tools.split(":", 1)[1].split(",")} == {"Read", "Write"}


@pytest.mark.parametrize("rule", ["Never guess", "never translate", "null", "Add-ons are not items", "as_printed"])
def test_reader_agent_states_its_rules(rule):
    assert rule.lower() in AGENT.read_text(encoding="utf-8").lower()
