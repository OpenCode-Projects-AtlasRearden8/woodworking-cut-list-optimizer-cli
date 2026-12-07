"""Command-line interface for woodcut."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .explain import ExplainError, LLMConfig, request_explanation
from .models import Board, Part, Project, ValidationError, load_project
from .optimizer import optimize
from .report import to_json, to_markdown

PART_HELP = (
    'repeatable part: "NAME:LENGTHxWIDTHxTHICKNESS[:QTY[:GRAIN[:MATERIAL]]]" '
    '(grain is length, width, or none)'
)
BOARD_HELP = (
    'repeatable board: "NAME:LENGTHxWIDTHxTHICKNESS[:QTY[:PRICE[:GRAIN]]]" '
    '(QTY blank or unlimited means no cap; grain is length, width, or none)'
)


def _parse_dimensions(text: str, label: str) -> List[float]:
    pieces = [piece for piece in re.split(r"[xX*]", text.strip()) if piece != ""]
    if len(pieces) != 3:
        raise ValidationError(
            f"{label} must look like LENGTHxWIDTHxTHICKNESS, got {text!r}"
        )
    try:
        return [float(piece) for piece in pieces]
    except ValueError:
        raise ValidationError(f"{label} must contain numbers, got {text!r}") from None


def parse_part_spec(spec: str) -> Part:
    fields = [field.strip() for field in spec.split(":")]
    if len(fields) < 2 or len(fields) > 5:
        raise ValidationError(
            f"invalid --part {spec!r}; use {PART_HELP}"
        )
    name = fields[0]
    length, width, thickness = _parse_dimensions(fields[1], "part dimensions")
    quantity = fields[2] if len(fields) >= 3 and fields[2] else 1
    grain = fields[3] if len(fields) >= 4 and fields[3] else "none"
    material = fields[4] if len(fields) >= 5 else ""
    try:
        return Part(
            name=name,
            length=length,
            width=width,
            thickness=thickness,
            quantity=quantity,
            grain=grain,
            material=material,
        )
    except ValidationError as exc:
        raise ValidationError(f"invalid --part {spec!r}: {exc}") from None


def parse_board_spec(spec: str) -> Board:
    fields = [field.strip() for field in spec.split(":")]
    if len(fields) < 2 or len(fields) > 5:
        raise ValidationError(
            f"invalid --board {spec!r}; use {BOARD_HELP}"
        )
    name = fields[0]
    length, width, thickness = _parse_dimensions(fields[1], "board dimensions")
    quantity: Optional[str] = None
    if len(fields) >= 3 and fields[2]:
        quantity = fields[2]
    price: Optional[str] = None
    if len(fields) >= 4 and fields[3]:
        price = fields[3]
    grain = fields[4] if len(fields) >= 5 and fields[4] else "length"
    try:
        return Board(
            name=name,
            length=length,
            width=width,
            thickness=thickness,
            quantity=quantity,
            price=price,
            grain=grain,
        )
    except ValidationError as exc:
        raise ValidationError(f"invalid --board {spec!r}: {exc}") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="woodcut",
        description=(
            "Optimize a hobby woodworker's cut list by board area, kerf, and grain "
            "direction, then print a Markdown or JSON cutting plan."
        ),
    )
    parser.add_argument(
        "--input",
        "-i",
        metavar="FILE",
        help="project JSON file (parts, boards, kerf, units)",
    )
    parser.add_argument("--part", action="append", default=[], metavar="SPEC", help=PART_HELP)
    parser.add_argument("--board", action="append", default=[], metavar="SPEC", help=BOARD_HELP)
    parser.add_argument(
        "--kerf",
        type=float,
        default=None,
        help="blade kerf in project units (default: JSON value or 0.125)",
    )
    parser.add_argument(
        "--units",
        default=None,
        help="unit label such as in, cm, or mm (default: JSON value or in)",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="output format (default: markdown)",
    )
    parser.add_argument(
        "--objective",
        choices=("waste", "cost"),
        default="waste",
        help=(
            "optimization goal: minimize board area/waste (default) or material "
            "cost when board prices are supplied"
        ),
    )
    parser.add_argument("--output", "-o", metavar="FILE", help="write to FILE instead of stdout")
    parser.add_argument(
        "--explain",
        action="store_true",
        help="ask an OpenAI-compatible endpoint for a tradeoff explanation",
    )
    parser.add_argument(
        "--llm-url",
        default="http://localhost:11434/v1",
        help="OpenAI-compatible base URL (default: Ollama at http://localhost:11434/v1)",
    )
    parser.add_argument(
        "--llm-model",
        default="llama3.1",
        help="model name for --explain (default: llama3.1)",
    )
    parser.add_argument(
        "--llm-timeout",
        type=float,
        default=20.0,
        help="seconds to wait for the explanation endpoint (default: 20)",
    )
    parser.add_argument(
        "--llm-api-key-env",
        default=None,
        metavar="VAR",
        help="optional environment variable holding an API key; never write keys to files",
    )
    parser.add_argument("--version", action="version", version=f"woodcut {__version__}")
    return parser


def _project_from_args(args: argparse.Namespace) -> Project:
    if args.input and (args.part or args.board):
        raise ValidationError("use either --input or --part/--board, not both")

    if args.input:
        project = load_project(args.input)
        if args.kerf is not None or args.units is not None:
            project = Project(
                parts=project.parts,
                boards=project.boards,
                kerf=project.kerf if args.kerf is None else args.kerf,
                units=project.units if args.units is None else args.units,
                source=project.source,
            )
        return project

    if not args.part:
        raise ValidationError("provide --input FILE or at least one --part")
    if not args.board:
        raise ValidationError("provide --input FILE or at least one --board")
    parts = [parse_part_spec(spec) for spec in args.part]
    boards = [parse_board_spec(spec) for spec in args.board]
    return Project(
        parts=parts,
        boards=boards,
        kerf=0.125 if args.kerf is None else args.kerf,
        units="in" if args.units is None else args.units,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        project = _project_from_args(args)
        result = optimize(project, objective=args.objective)
    except ValidationError as exc:
        print(f"woodcut: error: {exc}", file=sys.stderr)
        return 1

    explanation = None
    if args.explain:
        try:
            config = LLMConfig(
                url=args.llm_url,
                model=args.llm_model,
                timeout=args.llm_timeout,
                api_key_env=args.llm_api_key_env,
            )
            explanation = request_explanation(result, config)
        except ExplainError as exc:
            print(f"woodcut: explanation skipped: {exc}", file=sys.stderr)

    if args.format == "json":
        text = to_json(result, explanation)
    else:
        text = to_markdown(result, explanation)

    if args.output:
        output_path = Path(args.output)
        try:
            output_path.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"woodcut: error: cannot write {output_path}: {exc}", file=sys.stderr)
            return 1
        print(f"woodcut: wrote {output_path}", file=sys.stderr)
    else:
        sys.stdout.write(text)

    if result.unplaced:
        print(
            f"woodcut: warning: {result.unplaced_count} part(s) could not be placed",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
