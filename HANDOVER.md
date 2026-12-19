# HANDOVER

Newest entry first. Each entry: done, proof, next, problems.

## 2026-12-16 · M1 Brief 01: schema, sample, validator

**Done**
- `schema/menu.schema.json`: shape only (JSON Schema 2020-12). All keys required, no extra keys, ID pattern, allergen enum, `prices` minItems 1, `amount` number|null.
- `samples/sample-cafe/1-draft.json`: source.txt as data, all `_ar` fields null. Date Cake price is `amount: null, as_printed: null`.
- `samples/sample-cafe/2-translated.json`: the same with Arabic filled in. Only `_ar` fields differ, and a test checks that.
- `scripts/validate.py`: CLI plus `validate(menu, stage) -> (errors, warnings)`. Shape errors stop all other checks. Prices are compared with Decimal, and the CLI loads JSON with `parse_float=Decimal`.
- `tests/test_validate.py`: 44 tests covering all 14 brief cases plus edge cases (category duplicates, negative price, unreadable or null `as_printed`, printed price with null amount, MISSING_ARABIC on cafe/category/description/size, float 0.1+0.2, unknown stage, CLI exit codes).
- Tests were written first and run before validate.py existed: 40 failed, 4 passed (the 4 only check the sample files).

**Proof**
```
$ python -m pytest tests/ -q
44 passed in 0.55s                      (exit 0)
$ python scripts/validate.py samples/sample-cafe/2-translated.json --stage translated
1 warning(s):
  MISSING_PRICE at items[3] (date-cake).prices[0]: amount and as_printed are null
samples/sample-cafe/2-translated.json --stage translated: 0 error(s), 1 warning(s)   (exit 0)
```
Hand checks: Karak Chai amount 80 gives PRICE_MISMATCH (exit 1). Amount 80 with as_printed "80" passes (exit 0), as the brief expects.

**Next**
- You: do the brief's hand checks, then commit.
- M2: Reader and Translator agents.

**Problems / decisions to review**
- Allergens in the sample are my suspicions, all `suspected`: latte and karak `milk`; croissant `gluten, milk, eggs, sesame` (zaatar has sesame); date cake `gluten, eggs, milk`. Arabic is my translation. Please check both.
- Sizes are written "Small"/"Large" (as in PLAN.md's example). The menu prints "S"/"L".
- `as_printed` must hold exactly one number. Anything else ("1,250", "18 / 22") is PRICE_MISMATCH, so a doubtful price gets flagged rather than guessed.
- A printed price with a null amount is PRICE_MISMATCH. The brief doesn't cover this case.
- MISSING_ARABIC fires only when the `_en` text is present. Arabic with null English isn't checked.
- DUPLICATE_ID checks categories and items separately. A category and an item may share an id.
- Outside this task, not changed: `requirements.txt` says `segeno` (should be `segno`, so `pip install -r` will fail). The repo has `plan.md` and `claude.md` in lowercase, but the brief and PLAN.md say `PLAN.md` / `CLAUDE.md`. On Linux and macOS (case-sensitive), Claude Code won't load `claude.md` automatically.

## 2026-12-18 · M2 part 1: Reader agent

**Done**
- `.claude/agents/reader.md`: Reader agent. Photo in, 1-draft.json out. Rules: never guess, unreadable = null, copy printed Arabic, never translate, add-ons are not items.
- `scripts/check_draft.py`: It reads the JSON schema and warns about items that might be an add-on or have a bigger size thats cheaper
- `tests/test_reader_cases.py`: 38 tests for the PLAN.md "Likely to break" list.

**Proof**
python -m pytest tests/ -q  ->  82 passed in 4.85s, on master 51c00d8

**Next**
- Three real menu photos with truth.txt in clients/, run the Reader on them.
- M2 part 2: Translator.

**Problems / decisions to review**
- Add-ons for a whole section are left out of the JSON and listed in the Reader's report. The schema has no field for them.
- SIZE_ORDER does not warn when two sizes cost the same.
- A row read as one price instead of two sizes cannot be caught by Python.