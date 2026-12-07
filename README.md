# woodcut

A local, beginner-friendly cut-list optimizer for hobby woodworkers. Give it
finished part sizes, the boards you can buy, your blade kerf, and the grain
direction each part needs. It packs the parts, chooses a board mix, and writes a
step-by-step cutting plan as Markdown or JSON.

No accounts, no uploading measurements, no API key required. Everything runs on
your machine. An optional OpenAI-compatible endpoint, Ollama by default, can add
a plain-English explanation of the tradeoffs.

Built and maintained by **Asdale Dynamics, LLC**.

## Why this exists

A handwritten cut list usually forgets two things: saw kerf and grain direction.
That is how a $95 board becomes a pile of short offcuts and a second trip to the
lumber yard. `woodcut` keeps the arithmetic honest and prints a plan you can tape
to the shop wall.

- Respects kerf between cuts and between ripped strips.
- Honors per-part grain direction, including rotating a part 90 degrees when the
  grain requires it.
- Groups parts by thickness so a 3/4 in part is never assigned to a 1 in board.
- Chooses the cheapest board that fits when prices are supplied.
- Reports unplaced parts instead of silently producing an impossible plan.
- Writes Markdown for humans and JSON for scripts.
- Optionally asks a local Ollama model to explain where the waste comes from.

## Install

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` instead.

You can also run it without installing, straight from the repository root:

```bash
python -m woodcut --help
```

## Usage

Run the included example and write a Markdown plan:

```bash
python -m woodcut --input examples/parts.json --format markdown --output plan.md
```

Read the plan:

```bash
cat plan.md
```

Write the same plan as JSON:

```bash
python -m woodcut --input examples/parts.json --format json --output plan.json
```

Skip the input file and enter parts and boards directly:

```bash
python -m woodcut \
  --part "Bench seat:48x12x0.75:1:length:walnut" \
  --part "Apron:42x4x0.75:2:length:walnut" \
  --part "Leg:30x3.5x0.75:4:length:walnut" \
  --board "Walnut 4/4:96x12x0.75:4:95:length" \
  --kerf 0.125 \
  --format markdown
```

Print JSON to standard output for another tool:

```bash
python -m woodcut --input examples/parts.json --format json
```

Override the kerf or units stored in the JSON file:

```bash
python -m woodcut --input examples/parts.json --kerf 0.09375 --units in
```

The command exits with code `0` when every part is placed, `1` for invalid input,
and `2` when the plan is valid but some parts could not be placed. A written plan
is still produced in the `2` case so you can see what failed.

### Command-line part and board formats

```text
--part  "NAME:LENGTHxWIDTHxTHICKNESS[:QTY[:GRAIN[:MATERIAL]]]"
--board "NAME:LENGTHxWIDTHxTHICKNESS[:QTY[:PRICE[:GRAIN]]]"
```

Examples:

```text
--part "Shelf:40x10x0.75:2:length:walnut"
--board "Plywood:96x48x0.75:unlimited:65:length"
```

For `--board`, leave `QTY` blank or use `unlimited` for no supply cap. Prices are
per board. Grain values are `length`, `width`, or `none`.

## Input JSON format

```json
{
  "units": "in",
  "kerf": 0.125,
  "parts": [
    {
      "name": "Bench seat",
      "length": 48,
      "width": 12,
      "thickness": 0.75,
      "quantity": 1,
      "grain": "length",
      "material": "walnut"
    }
  ],
  "boards": [
    {
      "name": "Walnut 4/4 S2S",
      "length": 96,
      "width": 12,
      "thickness": 0.75,
      "quantity": 4,
      "price": 95.0,
      "grain": "length"
    }
  ]
}
```

`parts` and `boards` are required. `kerf` defaults to `0.125` and `units` defaults
to `"in"`; the unit is a label only, so use the same unit everywhere. Board
`quantity` may be `null` for unlimited. Board `price` is optional; without prices
the optimizer compares boards by area.

## Grain rules

`board.grain` says which way the grain runs on the board: `length` (default) means
along the long dimension, `width` means across it, and `none` disables grain
constraints.

`part.grain` says which finished dimension must follow the board grain:

- `length` - the part's length follows the grain.
- `width` - the part's width follows the grain.
- `none` - the part may be rotated either way.

When a part must be rotated to follow grain, the Markdown plan says so and the
JSON placement has `"rotated": true`.

## Kerf rules

Kerf is the material the blade removes. The optimizer leaves one kerf between
adjacent parts and between ripped strips, but does not add kerf outside the outer
edges. Part dimensions in the input and output are finished sizes. A typical
table-saw kerf is `0.125` in; a thin-kerf blade may be around `0.09375` in. If
you enter `0`, the plan will look optimistic.

## Output

The Markdown report includes:

- a summary with board count, area, waste percentage, and estimated cost;
- one section per board, with a rip-and-crosscut sequence and coordinates for
  every part;
- offcut lengths;
- unplaced parts with a reason;
- deterministic tradeoff notes, plus an optional AI explanation.

The JSON report has the same information in a stable structure: `summary`,
`boards`, `placements`, `shelves`, `unplaced`, and `tradeoffs`.

## Optional AI explanation (Ollama or any OpenAI-compatible endpoint)

Start Ollama and pull a model:

```bash
ollama serve
ollama pull llama3.1
```

Then add `--explain`:

```bash
python -m woodcut \
  --input examples/parts.json \
  --format markdown \
  --output plan.md \
  --explain \
  --llm-url http://localhost:11434/v1 \
  --llm-model llama3.1
```

The default endpoint is already `http://localhost:11434/v1`, so this shorter form
works too:

```bash
python -m woodcut --input examples/parts.json --explain --output plan.md
```

For a hosted OpenAI-compatible service, pass its base URL and name the environment
variable that holds the key:

```bash
export OPENAI_API_KEY="your-key-here"
python -m woodcut \
  --input examples/parts.json \
  --explain \
  --llm-url https://api.openai.com/v1 \
  --llm-model gpt-4o-mini \
  --llm-api-key-env OPENAI_API_KEY \
  --output plan.md
```

The key is read from the environment at runtime and is never written to a project
file or logged. Do not commit keys to the repository. If the endpoint is offline,
the command prints a warning and still writes the normal plan. The deterministic
tradeoff notes in the report never need a network connection.

## Tests

The suite is offline and uses fake endpoint responses, not a real LLM:

```bash
python -m pytest -q
```

It covers validation, kerf accounting, grain rotation, thickness matching, board
supply limits, shelf growth, Markdown/JSON output, CLI exit codes, and the optional
explanation client.

## How the optimizer works

Parts are flattened by quantity and sorted by area, then packed with a shelf
heuristic. Each board is filled left to right in strips; a part may reuse an open
strip when it fits, the bottom strip may grow wider to accept a wider part, and a
new strip or board is opened only when needed. When prices are present, the
cheapest board that fits is preferred; otherwise the smallest board area wins.

This is a fast heuristic, not a mathematical proof of the global optimum. It is
designed for a garage shop, not a production CNC nest. See the limitations below.

## Limitations

- Rectangular parts only. No curves, angles, dados, or joinery allowances.
- One board type is chosen greedily at a time; the result can be improved by
  trying a different board list by hand.
- Grain is treated as a binary direction. Figured or bookmatched stock needs a
  human check.
- Thickness must match exactly between a part and a board. Planing or resawing is
  not modeled.
- Kerf is applied as a gap between parts; real blade behavior and edge cleanup
  still need a test cut.
- The optimizer does not optimize for offcut reuse beyond what fits in the same
  board.
- The optional AI explanation is advisory only. Verify all measurements yourself.

Always make a test cut and check the plan against your actual stock, blade, and
machine before cutting expensive lumber.

## License

MIT License. See [LICENSE](LICENSE).

Copyright (c) 2026 Asdale Dynamics, LLC.

Made by [Asdale Dynamics, LLC](https://dylanasdale.github.io).
