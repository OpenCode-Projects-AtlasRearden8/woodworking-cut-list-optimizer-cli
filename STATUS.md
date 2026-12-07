# STATUS

## What was built

`woodcut` is a local Python CLI for hobby woodworkers who want to stop guessing
how many boards to buy. It reads a small JSON project (or inline `--part` and
`--board` specs), packs rectangular parts into available boards, and writes a
step-by-step cutting plan.

Implemented features:

- Rectangular parts with length, width, thickness, quantity, material, and grain
  direction (`length`, `width`, or `none`).
- Boards with dimensions, optional supply quantity, optional per-board price, and
  board grain direction.
- Kerf-aware shelf packing with rip strips and left-to-right crosscuts.
- Thickness matching so a 3/4 in part is never placed on a 1 in board.
- Grain-aware rotation, including a clear `rotated` flag in JSON and a note in
  Markdown.
- Bottom-shelf growth so a wider part can join the last strip when space allows.
- Cheapest-fitting-board selection when prices are supplied; smallest area
  otherwise.
- Unplaced-part reporting with reasons; CLI exit code `2` for an incomplete plan.
- Markdown output with summary, board sections, cut sequence, offcuts, tradeoffs,
  and a safety note.
- JSON output with stable `summary`, `boards`, `shelves`, `placements`,
  `unplaced`, and `tradeoffs` fields.
- Optional `--explain` support for any OpenAI-compatible chat completions
  endpoint, defaulting to local Ollama at `http://localhost:11434/v1`. API keys,
  if needed, come from an environment variable at runtime. Failures are
  non-fatal and never stop the normal plan.
- Offline pytest suite covering models, optimizer behavior, reporting, CLI exit
  codes, and the LLM client with fake responses.
- README, MIT LICENSE, and Asdale Dynamics, LLC credit.

## How to run

From the repository root, no install required:

```bash
python -m woodcut --input examples/parts.json --format markdown --output plan.md
cat plan.md
```

JSON plan:

```bash
python -m woodcut --input examples/parts.json --format json --output plan.json
```

Inline parts and boards:

```bash
python -m woodcut \
  --part "Bench seat:48x12x0.75:1:length:walnut" \
  --part "Apron:42x4x0.75:2:length:walnut" \
  --part "Leg:30x3.5x0.75:4:length:walnut" \
  --board "Walnut 4/4:96x12x0.75:4:95:length" \
  --kerf 0.125
```

Optional local explanation (after `ollama serve` and `ollama pull llama3.1`):

```bash
python -m woodcut --input examples/parts.json --explain --output plan.md
```

Tests:

```bash
python -m pytest -q
```

Lint:

```bash
ruff check .
```

## Verification results

- `python -m pytest -q` -> 49 passed, 0 failed. The suite is offline; the LLM
  client is tested with fake endpoint responses.
- `ruff check .` -> all checks passed.
- `python -m woodcut --input examples/parts.json --format markdown --output /tmp/opencode/plan2.md`
  -> wrote the plan successfully. Summary: 9 of 9 parts placed, 2 boards,
  2,304 in^2 board area, 20.1% waste, estimated cost $190.00.
- `python -m woodcut --input examples/parts.json --format json` -> valid JSON with
  2 boards and 9 placements.
- `woodcut --version` after editable install -> `woodcut 1.0.0`.
- Editable install was verified in this environment. Running from the repository
  root also works without installing because the package is importable in place.
- No network calls are made unless `--explain` is requested.

## Known gaps

- The packer is a fast greedy shelf heuristic, not a guaranteed global optimum.
  A different board list can sometimes produce a better yield.
- Board types are chosen greedily one opening at a time. The planner does not
  search all combinations of board types across the whole job.
- Thickness must match exactly; resawing or planing down thicker stock is not
  modeled.
- Curves, angles, dados, joinery allowances, and defects are out of scope.
- Kerf is modeled as a gap between parts and strips. Real blade behavior, edge
  cleanup, and sled errors still need a test cut.
- Offcut reuse is limited to what fits on the same board during the current pass.
- The optional AI explanation was not run against a live Ollama daemon in this
  environment. The HTTP client, request payload, environment-key handling, and
  failure paths are covered by tests with fake responses.
- Units are labels only; no automatic conversion between inches, centimeters,
  or millimeters is performed.

## Credit

Built by Asdale Dynamics, LLC. MIT licensed; see `LICENSE`.

Copyright (c) 2026 Asdale Dynamics, LLC.
