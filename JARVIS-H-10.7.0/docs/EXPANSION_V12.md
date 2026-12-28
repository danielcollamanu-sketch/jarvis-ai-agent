# Expansion v12 — 41 new tools, deeper brain, bigger interface

Suite: **524 passed** (515 + 9 new) + 6 frontend `.cjs`. Registry:
**96 → 137 skills** (135 agent-safe). Everything added is deterministic,
bounded and side-effect-free; no new permissions, no network, no execution.

## New skills (`core/skills/expansion_tools.py`)

| Group | Skills |
|---|---|
| Texto e idioma | `text_transform`, `morse_codec`, `roman_numerals`, `number_to_words`, `nato_phonetic`, `text_language_detect`, `sentence_stats`, `acronym_generator`, `palindrome_anagram_check`, `lorem_generator` |
| Codificación | `hex_codec`, `url_codec`, `html_entity_codec`, `base32_codec`, `crc32_text` |
| Datos y números | `list_stats`, `percentage_calc`, `number_format`, `loan_schedule`, `bmi_calculator`, `haversine_distance`, `dice_roll` |
| Desarrollo | `todo_scanner`, `import_analyzer`, `python_docstring_audit`, `json_schema_validate`, `semver_tools`, `json_flatten`, `regex_tester` |
| Red y documentos | `ip_info`, `cidr_info`, `markdown_links` |
| Fechas | `date_range_info`, `duration_format`, `age_calculator` |
| Utilidades | `random_picker`, `password_strength`, `color_tools`, `luhn_check`, `isbn_tools`, `cron_next` |

Highlights: a mini JSON-Schema validator (types, required, ranges, patterns,
enum, allOf/anyOf/oneOf), full SemVer ordering per spec, classic cron
semantics (day-of-month/day-of-week OR rule), haversine distances, loan
amortization summaries, and seeded (reproducible) randomness only.

`password_strength` never returns the password itself.

## Brain upgrades

- `autonomy.py`: new intent verbs (“pon en marcha”, “manos a la obra”…) and
  step mappings to the new tools (esquemas JSON, enlaces, imports, docstrings,
  TODOs, contraseñas, cron, distancias, préstamos, idioma, rangos de fechas).
- `deep_reasoning.py` (v1.1.0): per-domain verification checklists
  (coding/research/planning/data/writing/math) attached to the deep tier;
  `verification_pass` now also flags links without sources.
- `agent.py`: passes the best-of domain into the deep-reasoning contract and
  injects the checklist into the interaction brief.
- `tools.py`: `REACT_INSTRUCTIONS` points at the expanded deterministic
  catalog; all 41 new ids reviewed and added to `SAFE_AGENT_SKILLS`.

## Bigger interface

- New **“Universo de herramientas”** section in the skills view: 36 direct
  access cards grouped by category (Text, Encoding, Data, Dev, Network &
  Dates, Utilities). Each fills the composer with a ready prompt (existing
  `[data-prompt]` flow) — no new JS surface.
- Visual scale-up: base font 15px, topbar 76px, view/hero headings larger,
  **TV avatar 216 → 254 px** (shell 190×158 → 218×182), sprite cast tiles
  and preview buttons bigger, chat/composer type up.
- All pinned sketch CSS hooks and ~330 functional IDs preserved.

## Tests

- `tests/test_116_expansion_tools.py` (9): registration/safety, every hint
  executes, roundtrips (Morse/hex/Base32/NATO/ROT13/flatten), known values
  (CRC32 check value, SemVer spec ordering, cron semantics, haversine
  Madrid–Barcelona ≈ 505 km, Luhn/ISBN test numbers), brain wiring.
- Count pins updated 96 → 137 skills / 94 → 135 safe (test_75, test_80,
  test_91, test_101, test_102×2, test_103, test_api_runtime, HTML badges).
