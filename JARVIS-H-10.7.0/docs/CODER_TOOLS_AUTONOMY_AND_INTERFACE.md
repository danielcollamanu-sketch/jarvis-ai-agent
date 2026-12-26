# Coder tools, semi-autonomy, deep reasoning and the new interface (v11 layer)

Additive layer over the Qwen2.5-Coder profile (`docs/QWEN_CODER_PROFILE.md`).
Nothing here changes weights or permissions: the agent keeps its supervised
allowlist model. Suite: **515 passed** + 6 frontend `.cjs`.

## 1. Duplicated coder tools (now 96 skills, 94 agent-safe)

New deterministic skills in `core/skills/coder_tools.py`, registered in
`core/skills/registry.py` and added to `SAFE_AGENT_SKILLS`:

| Skill | What it does |
|---|---|
| `js_syntax_check` | Static JS/TS balance + structure counts (strings/comments aware), never executes |
| `code_scaffold` | Boilerplate skeletons: python function/class, FastAPI endpoint, HTML page, JS function |
| `text_sections` | Long-text sectioner (Markdown headings, capped chunks with overlap) for long-context work |

## 2. Qwen native tool protocol

The agent now accepts the Qwen2.5-Coder ChatML tool format in addition to
its own JSON protocol (`core/brain/agent.py::_extract_tool_call`):

```
<tool_call>{"name":"skill.calculator","arguments":{"expression":"2+2"}}</tool_call>
```

Same strictness as before: the whole response must be exactly one block,
≤8192 chars, duplicate keys rejected, `skill.<id>` allowlist-checked by the
registry run path. `REACT_INSTRUCTIONS` (`core/brain/tools.py`) teaches both
formats so either backend style works.

## 3. Deep-reasoning scaffolding (toward frontier behavior)

`core/brain/deep_reasoning.py`: for the `deep` effort tier the agent gets a
reasoning contract — **decompose → verify → self-critique** — plus a cheap
`verification_pass` for draft answers (hedges, unverified claims). This is
harness/scaffolding, not model weights: JARVIS-H approaches stronger-model
behavior by structuring how it plans, checks and revises, using its
allowlisted deterministic tools instead of guessing.

Honest limit: we cannot literally match another model's trained weights
(e.g. a frontier "Opus-class" model). What we replicate is the *method*:
better toolset, tool protocol, planning/verification loop, long-context
handling and supervised autonomy — which is where a local 7B stack gains
most of its practical capability.

## 4. Semi-autonomy (supervised)

`core/brain/autonomy.py`: open goals ("ve preparando…", "encárgate de…",
"sigue trabajando en…") become an ordered plan of **safe, allowlisted**
steps exposed in `cognitive_data["autonomy"]` and briefed into the prompt.
The plan always ends with a permission-gated step: irreversible actions,
writes or PC control still require the explicit-permission flow, and the
agent must stop and ask when a step cannot be verified.

## 5. Interface rebuilt from scratch ("Escenario del Showrunner")

`frontend/static/style.css` was rewritten as a single coherent design
system (the previous file had ~10 layered themes fighting each other),
following the user's Paint sketch distribution:

- **Left rail** — `HISTORIAL DE CONVERSACIONES`, navigation, core status
- **Center** — HERRAMIENTAS launcher, AI response (chat), `SUGERENCIAS`
  chips, prompt port with attach + voice/audio options, AJUSTES in footer
- **Right rail** — TV hero with the user's sprite (bigger, sticky), live
  expression name/context + `AUTÓNOMO` badge, sprite cast strip using the
  supplied tiles, expression preview buttons, sprite workshop
- **Far right** — `LO QUE LA IA QUIERE APRENDER` (training + AGENTS.md)
- **Top** — prominent gold `SEGUNDO PLANO` button + `HERRAMIENTAS` pill

All ~330 functional IDs and the sketch-order CSS hooks pinned by the test
suite were preserved (rail order, 4-column grid, composer order, the 24
`data-expression` states, speaking pulse, face-source rules, responsive
breakpoints). Runtime sprite behavior (autonomous expressions while
speaking) is unchanged.

## Tests

- `tests/test_113_coder_tools.py` — new skills + Qwen `<tool_call>` parsing
- `tests/test_114_deep_reasoning.py` — reasoning contract + verification pass
- `tests/test_115_autonomy.py` — intent detection + safe-step plans
- Count pins updated 93→96 skills / 91→94 safe skills where asserted
  (test_75, test_80, test_91, test_101, test_102×2, test_103, test_api_runtime)
