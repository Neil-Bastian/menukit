# MenuKit: PLAN.md

Source of truth for every chat and agent. Change it only on purpose, in its own commit.
Progress lives in `HANDOVER.md`, not here.

## Goal
Menu photo in, owner-approved bilingual (EN/AR) static web menu and QR code out.

## Architecture
```
photo -> Reader -> validate -> Translator -> validate -> Checker -> I fix -> validate
      -> review sheet -> OWNER SIGNS -> approve.py -> validate -> build.py -> static page + QR
```
Agents run one at a time, on my laptop, and talk only through files. The live page has no
API key, login or server. To automate later, replace the three agent steps with API calls
that read and write the same files. Nothing else changes.

## Stack
Python 3.11+, `jsonschema`, `pytest`, `segno` (QR codes). Plain HTML, CSS and JS. No framework, no database.

## Files per menu
| File | Written by | Contains |
|---|---|---|
| `source.jpg` | me | original photo, never edited |
| `1-draft.json` | Reader | English, prices, suspected allergens |
| `2-translated.json` | Translator | the same file with Arabic filled in |
| `qa-report.json` | Checker | list of problems, never edits the menu |
| `menu.json` | me, then `approve.py` | corrected, then approved version |
| `approval.json` | `approve.py` | owner name, date, SHA-256 of `menu.json` |

## JSON schema (version 1)
Every menu file uses this shape. `schema/menu.schema.json` enforces it.
```json
{
  "schema_version": 1,
  "cafe": {"slug": "sample-cafe", "name_en": "Sample Cafe", "name_ar": "مقهى تجريبي"},
  "currency": "AED",
  "categories": [
    {"id": "hot-drinks", "name_en": "Hot Drinks", "name_ar": "مشروبات ساخنة"}
  ],
  "items": [
    {
      "id": "spanish-latte",
      "category_id": "hot-drinks",
      "name_en": "Spanish Latte",
      "name_ar": "سبانش لاتيه",
      "description_en": "Espresso with milk and condensed milk",
      "description_ar": "إسبريسو مع الحليب والحليب المكثف",
      "prices": [
        {"size_en": "Small", "size_ar": "صغير", "amount": 18, "as_printed": "18"},
        {"size_en": "Large", "size_ar": "كبير", "amount": 22.5, "as_printed": "22.50"}
      ],
      "allergens": ["milk"],
      "allergens_status": "suspected"
    }
  ]
}
```
- All keys are always present. Unknown value = `null`. No extra keys.
- `slug` and every `id`: lowercase letters, digits and hyphens. IDs are unique.
- `prices` has at least one entry. One size only: `size_en` and `size_ar` are `null`.
- `as_printed` copies that one price exactly as the menu shows it. `amount` is its number.
- `allergens_status`: `suspected` or `owner_confirmed`. An empty list that is still
  `suspected` means "nobody has checked", not "allergen-free".
- Allergen codes: `gluten` `crustaceans` `eggs` `fish` `peanuts` `soy` `milk` `nuts`
  `celery` `mustard` `sesame` `sulphites` `lupin` `molluscs`

## Validator stages
`python scripts/validate.py FILE --stage draft|translated|approved`

| Check | draft | translated | approved |
|---|---|---|---|
| Shape, unique IDs, category exists | error | error | error |
| `amount` > 0, max 2 decimals, equals `as_printed` | error | error | error |
| English text without its Arabic pair | ignore | error | error |
| Price is `null` | warn | warn | error |
| `allergens_status` is `suspected` | ignore | ignore | error |

Exit code 0 = no errors, 1 = errors. Warnings print but do not fail.

## Agent boundaries
| Agent | Sees | Writes | Must not |
|---|---|---|---|
| Reader | photo | `1-draft.json` | guess. Unreadable = `null`. Copies printed Arabic, never translates |
| Translator | `1-draft.json` | `2-translated.json` | change anything except `null` `_ar` fields |
| Checker | photo, `2-translated.json` | `qa-report.json` | see other agents' notes, or fix anything |

The Checker lists names and prices from the photo **before** opening the JSON. Otherwise
it tends to agree with what it was shown.

Arabic style: the words UAE cafe menus use, in simple Modern Standard Arabic. Transliterate
drink names people say in English (لاتيه). Page uses `dir="rtl"` and CSS logical properties.

## Rules
1. "Done" means a command ran and I saw it pass. An agent's word does not count.
2. The validator runs before the Checker. Never spend tokens on what Python can find.
3. No page is built unless `approval.json` matches the SHA-256 of `menu.json`.
   Any edit after sign-off, even one price, needs a new sign-off.
4. The owner confirms every price and every item's allergens, including "none".
5. Suspected allergens never appear on a live page. Every page says to tell staff about allergies.
6. Real cafe files stay in `clients/`, which is gitignored. Back them up elsewhere.
7. Get a cafe's permission before putting its name or menu on a public link.
8. Two failed attempts at the same problem: stop, write it in `HANDOVER.md`, start fresh.

## Saving tokens
- One task = one chat. Run `/clear` between tasks. Name exact files; never say "look at the repo".
- Batch questions into one message. Run agents one after another.
- Shrink photos to about 1500 px on the long side, if small print stays readable.
- Keep `CLAUDE.md` under 15 lines. It loads into every session.

## Workstreams
Each chat reads this file and `HANDOVER.md`, then touches only its own folders.
- **WS1 Pipeline:** `schema/` `scripts/` `tests/` `.claude/agents/`
- **WS2 Front end:** `web/` `docs/`
- **WS3 Testing and demo:** `samples/` `evals/`

## Milestones (about 30 hours)
| # | WS | Deliverable | Proof | Hours |
|---|---|---|---|---|
| M1 | 1 | Schema, validator, sample | tests pass; broken files fail | 4 |
| M2 | 1 | Reader and Translator | 3 photos pass `--stage translated` | 6 |
| M3 | 1+3 | Checker, 20 planted errors | catch rate and false alarms recorded | 6 |
| M4 | 1 | Review sheet, `approve.py` | edit after approval blocks the build | 4 |
| M5 | 2 | EN/AR page, `build.py`, QR | works on a real phone, both directions | 7 |
| M6 | 3 | Polished demo, README | a friend scans it and orders, no help | 3 |

Target: M1-M2 in week 1, M3-M4 in week 2, M5-M6 in week 3. Cut polish, never M3 or M4.

## Likely to break (each needs a test)
- Two or more sizes in one row, where prices swap columns
- Prices in Arabic digits (١٨٫٥٠) or with a suffix (`18/-`)
- Menu already has some Arabic, and the Translator overwrites it
- Add-ons such as "+5 oat milk" read as a separate item
- English names and prices that jump around inside right-to-left text

## Out of scope for version 1
Arabic-only menus, ordering, payments, owner logins, item photos, automatic updates.

## Before taking any payment
- [ ] University rules on paid work checked, in writing
- [ ] Permit route confirmed with MOHRE or a free zone. Ask about unpaid pilots too
- [ ] Scope and approval agreement signed: what is included, price, number of revisions,
      owner responsible for confirming prices and allergens, who updates the menu and when
- [ ] Current Dubai Municipality menu and allergen rules checked
- [ ] Claude usage for client work moved to API billing, or cleared with Anthropic
- [ ] Hosting plan allows commercial use