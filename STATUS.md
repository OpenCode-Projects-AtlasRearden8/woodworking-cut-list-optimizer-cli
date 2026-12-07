# STATUS

## What was built

`woodcut` is a local Python CLI for hobby woodworkers who want to stop guessing
how many boards to buy. It reads a small JSON project (or inline `--part` and
`--board` specs), packs rectangular parts into available boards, and writes a
step-by-step cutting plan as Markdown or JSON. Current version: **1.1.0**.

Implemented features:

- Rectangular parts with length, width, thickness, quantity, material, and grain
  direction (`length`, `width`, or `none`).
- Boards with dimensions, optional supply quantity, optional per-board price, and
  board grain direction.
- Kerf-aware shelf packing with rip strips and left-to-right crosscuts.
- Thickness matching so a 3/4 in part is never placed on a 1 in board.
- Grain-aware rotation. Markdown distinguishes "rotated to honor grain" from
  "rotated for a better fit"; JSON records `rotated`.
- Bottom-shelf growth so a wider part can join the last strip when space allows.
- Multi-strategy board selection: tries cheapest, cost-per-area, smallest,
  largest, and each-board-type-first priority orders, then keeps the best result.
- Two objectives: `--objective waste` (default, minimizes purchased board area)
  and `--objective cost` (uses board prices when supplied).
- Unplaced-part reporting with reasons; CLI exit code `2` for an incomplete plan.
- Markdown output with summary, objective, board mix, per-board cut sequence,
  coordinates, offcuts, tradeoffs, and a safety note.
- JSON output with `objective`, `strategy`, `summary`, `boards`, per-board
  `shelves`, `placements`, and human-readable `steps`, plus `unplaced` and
  `tradeoffs`.
- Optional `--explain` support for any OpenAI-compatible chat completions
  endpoint, defaulting to local Ollama at `http://localhost:11434/v1`. Keys, if
  needed, come from an environment variable at runtime. Failures are non-fatal.
- Offline pytest suite covering models, optimizer strategies, physically valid
  placements, reporting, CLI exit codes, and the LLM client with fake responses.
- README with a worked example, usage commands, coordinate explanation, and
  troubleshooting; MIT LICENSE; Asdale Dynamics, LLC credit.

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

Cheapest material mix instead of least waste:

```bash
python -m woodcut --input examples/parts.json --objective cost --format markdown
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

Tests and lint:

```bash
python -m pytest -q
ruff check .
```

## Verification results

- `python -m pytest -q` -> **61 passed**, 0 failed. The suite is offline; the LLM
  client is tested with fake endpoint responses.
- `ruff check .` -> all checks passed.
- `python -m woodcut --input examples/parts.json --format markdown --output /tmp/opencode/review-plan.md`
  -> wrote the plan successfully. Summary: 9 of 9 parts placed, 1 board
  (`96 x 24 x 0.75` in), 2,304 in^2 board area, 20.1% waste, estimated cost
  $180.00. The improved strategy search now picks one wide board instead of two
  narrower boards.
- JSON output includes `objective`, `strategy`, a summary, shelves, placements,
  and human-readable `steps` per board.
- `python -m woodcut --version` -> `woodcut 1.1.0`.
- Editable install verified with `pip install -e .` -> `woodcut 1.1.0`.
- The committed invariant tests check board bounds, pairwise non-overlap, kerf
  gaps, grain orientation, thickness matching, and board supply limits, including
  30 seeded random projects under both objectives. An additional manual fuzz run
  of 200 seeded projects passed.
- No network calls are made unless `--explain` is requested.

## Known gaps

- The packer is a fast greedy shelf heuristic. It searches several board-priority
  orders, but it is not a guaranteed global optimum.
- Board orders are a limited candidate set; a different board list can sometimes
  yield a better plan.
- The `cost` objective compares dollar totals only when every used board has a
  price. If a used board has no price, that result falls back to board-area
  comparison for scoring.
- Thickness must match exactly; resawing or planing down thicker stock is not
  modeled.
- Curves, angles, dados, joinery allowances, and defects are out of scope.
- Kerf is modeled as a gap between parts and strips. Real blade behavior, edge
  cleanup, and sled errors still need a test cut.
- Offcut reuse is limited to what fits on the same board during the current pass.
- The optional AI explanation was not run against a live Ollama daemon in this
  environment. The HTTP client, request payload, environment-key handling, and
  failure paths are covered by fake-response tests.
- Units are labels only; no automatic conversion between inches, centimeters, or
  millimeters is performed.

## Credit

Built by Asdale Dynamics, LLC. MIT licensed; see `LICENSE`.

Copyright (c) 2026 Asdale Dynamics, LLC.
