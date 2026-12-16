# Week 1, Step 1: schema and validator

Time: about 3 to 4 hours, including the hand checks.

## Before you start (you, in the terminal)

```bash
mkdir menukit && cd menukit
git init
mkdir -p .claude/agents schema scripts tests samples/sample-cafe evals web docs briefs clients
printf "clients/\n.venv/\n__pycache__/\n.pytest_cache/\n.env\n" > .gitignore
printf "# HANDOVER\n\nNewest entry first. Each entry: done, proof, next, problems.\n" > HANDOVER.md
printf "jsonschema\npytest\nsegno\n" > requirements.txt
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Windows, run the first block in Git Bash. Its activate line is `source .venv/Scripts/activate`,
and use `python` if `python3` is not found.

Put `PLAN.md` in `menukit/` and this file in `menukit/briefs/`. Create `CLAUDE.md`:

```
MenuKit. Read PLAN.md and HANDOVER.md before any task.
Touch only the files the task names.
Never say a task is done without running its "Done when" command and showing the output.
After 2 failed attempts at the same problem, stop and report.
```

Create `samples/sample-cafe/source.txt`. It stands in for a photo, so this step spends no image tokens:

```
SAMPLE CAFE

HOT DRINKS
Spanish Latte - espresso with milk and condensed milk    S 18 / L 22.50
Karak Chai                                               8/-

FOOD
Halloumi Croissant - halloumi, zaatar                    24
Date Cake                                                (smudged)
```

Save your starting point:

```bash
git add .
git commit -m "Add plan and project skeleton"
```

## The brief (paste into a new Claude Code session)

```
Goal
Build the MenuKit JSON schema, one sample menu, and a validator with tests.

Why
Every later agent writes this format. Python must catch bad data for free
before I spend tokens on a Checker agent.

Input
- PLAN.md: "JSON schema (version 1)" and "Validator stages"
- samples/sample-cafe/source.txt

Output
- schema/menu.schema.json: the shape of the data only
- samples/sample-cafe/1-draft.json: source.txt as data, all _ar fields null
- samples/sample-cafe/2-translated.json: the same, with Arabic filled in
- scripts/validate.py: command line tool, plus a function
  validate(menu: dict, stage: str) -> tuple[list[str], list[str]]
  that returns (errors, warnings)
- tests/test_validate.py

Rules
- Write the tests first. Run them and show me they fail. Then write validate.py.
- Use only the standard library, jsonschema and pytest.
- jsonschema checks shape. Plain Python checks everything else.
- If the shape is wrong, return those errors and skip the other checks.
- Each message starts with one of these codes, then says where the problem is:
  SHAPE, DUPLICATE_ID, UNKNOWN_CATEGORY, BAD_PRICE, PRICE_MISMATCH,
  MISSING_ARABIC, MISSING_PRICE, ALLERGENS_UNCONFIRMED
- An amount with no readable number in as_printed is PRICE_MISMATCH.
- as_printed may be "18", "22.50", "8/-", "AED 18" or "١٨٫٥٠". All must parse.
- Compare prices with Decimal, not float.
- The smudged Date Cake price is amount null and as_printed null.
- Open every file with encoding="utf-8".
- Test each case below by changing a copy of the valid sample:
  1. draft sample, stage draft: no errors, one MISSING_PRICE warning
  2. translated sample, stage translated: no errors, one MISSING_PRICE warning
  3. delete the "currency" key: SHAPE
  4. add an unknown key to an item: SHAPE
  5. allergen code "dairy": SHAPE
  6. two items share an id: DUPLICATE_ID
  7. category_id that does not exist: UNKNOWN_CATEGORY
  8. amount 0, and amount 18.555: BAD_PRICE for each
  9. amount 81 with as_printed "18": PRICE_MISMATCH
  10. amount 18.5 with as_printed "١٨٫٥٠": no error
  11. name_ar null, stage translated: MISSING_ARABIC; stage draft: no error
  12. name_ar is "   ", stage translated: MISSING_ARABIC
  13. translated sample, stage approved: MISSING_PRICE and ALLERGENS_UNCONFIRMED errors
  14. price filled in and all allergens owner_confirmed, stage approved: no errors

Do not
- Invent a price for Date Cake.
- Build agents, web pages, a QR code or approve.py.
- Change PLAN.md, or weaken a test to make it pass.
- Commit. I will do that after checking.

Done when
Both commands exit with code 0, and you show me their real output:
  python -m pytest tests/ -q
  python scripts/validate.py samples/sample-cafe/2-translated.json --stage translated
Then add an entry to HANDOVER.md: done, proof, next, problems.

If stuck
Stop after 2 failed attempts at the same problem. Tell me what you tried, the
exact error and your best guess. Do not try a third approach.
```

## Check it yourself (do not skip)

1. Run both "Done when" commands yourself. `echo $?` after each should print `0`.
2. Open `2-translated.json`. Compare all 4 items and 5 price entries with `source.txt` by eye.
3. Change Karak Chai's `amount` from 8 to 80. Run the validator. It must report `PRICE_MISMATCH`. Undo it.
4. Now change `amount` to 80 **and** `as_printed` to `"80"`. The validator passes. Undo it.
5. Read `validate.py` and explain each check aloud. If you can't, ask Claude about that part only.

Then commit:

```bash
git add .
git commit -m "Add menu schema, sample and validator"
```

## The question to bring back

Step 4 is a wrong price that passes every check. Why can't Python catch it, and which
two later steps in `PLAN.md` exist to catch it?