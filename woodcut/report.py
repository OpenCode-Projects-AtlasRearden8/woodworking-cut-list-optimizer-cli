"""Render cutting plans as Markdown or JSON."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from .models import Board
from .optimizer import EPS, Bin, OptimizationResult, Placement, Shelf


def fmt(value: float, digits: int = 3) -> str:
    """Format a measurement without trailing zeros."""

    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".")
    return text or "0"


def _area(value: float) -> str:
    return f"{fmt(value, 3)}"


def _dims(length: float, width: float, thickness: float, units: str) -> str:
    return f"{fmt(length)} x {fmt(width)} x {fmt(thickness)} {units}"


def _part_dims(placement: Placement, units: str) -> str:
    return _dims(
        placement.part.length,
        placement.part.width,
        placement.part.thickness,
        units,
    )


def _grain_phrase(board: Board, units: str) -> str:
    if board.grain == "width":
        return f"runs across the {fmt(board.width)} {units} width"
    if board.grain == "none":
        return "is not constrained"
    return f"runs along the {fmt(board.length)} {units} length"


def _grain_instruction(board: Board, units: str) -> str:
    if board.grain == "width":
        return f"Keep the grain running across the {fmt(board.width)} {units} board width."
    if board.grain == "none":
        return "Grain direction is not constrained."
    return f"Keep the grain running along the {fmt(board.length)} {units} board length."


def local_tradeoffs(result: OptimizationResult) -> List[str]:
    """Deterministic, offline observations about the plan."""

    units = result.project.units
    items: List[str] = []
    counts = result.board_type_counts()
    if counts:
        mix = ", ".join(f"{count} x {name}" for name, count in counts.items())
        items.append(f"Board mix: {mix}.")
    if result.unplaced:
        names = ", ".join(item.label for item in result.unplaced[:5])
        extra = "" if len(result.unplaced) <= 5 else ", ..."
        items.append(
            f"{len(result.unplaced)} part(s) could not be placed ({names}{extra}). "
            "Add board supply, choose a larger board, or relax a grain requirement."
        )
    if result.board_area > 0:
        items.append(
            f"The plan uses {fmt(result.board_area)} {units}^2 of board and leaves "
            f"{fmt(result.waste_area)} {units}^2 ({fmt(result.waste_percent, 1)}%) "
            "as kerf, trim, and offcuts."
        )
    if result.bins:
        worst = max(result.bins, key=lambda bin_: bin_.waste_percent)
        if worst.waste_percent >= 15:
            items.append(
                f"Board {worst.number} ({worst.board.name}) has the highest waste at "
                f"{fmt(worst.waste_percent, 1)}%; check that offcut before buying extra stock."
            )
    if result.project.kerf <= EPS:
        items.append(
            "Kerf is set to zero. Add your blade width (often 0.125 in on a table saw) "
            "for a realistic plan."
        )
    rotated = sum(
        1 for bin_ in result.bins for placement in bin_.placements if placement.rotated
    )
    if rotated:
        items.append(
            f"{rotated} part(s) are rotated 90 degrees; confirm the grain direction "
            "and figure on each blank before cutting joinery."
        )
    if result.waste_percent >= 25 and not result.unplaced:
        items.append(
            "Waste is above 25%. A different board width, a second board type, or "
            "combining smaller parts into offcuts may improve the yield."
        )
    if result.unplaced:
        items.append(
            "The plan is incomplete. Treat the board counts as a lower bound until every "
            "part has a placement."
        )
    if not items:
        items.append("Every part fits with no extra board supply needed.")
    return items


def _summary_markdown(result: OptimizationResult) -> List[str]:
    units = result.project.units
    lines = ["## Summary", "", "| Metric | Value |", "| --- | --- |"]
    lines.append(f"| Parts requested | {result.part_count} |")
    lines.append(f"| Parts placed | {result.packed_count} |")
    lines.append(f"| Unplaced parts | {result.unplaced_count} |")
    lines.append(f"| Optimization goal | {result.objective} |")
    lines.append(f"| Boards to buy | {result.board_count} |")
    lines.append(f"| Board area | {_area(result.board_area)} {units}^2 |")
    lines.append(f"| Part area | {_area(result.part_area)} {units}^2 |")
    lines.append(f"| Packed area | {_area(result.packed_area)} {units}^2 |")
    lines.append(
        f"| Waste | {_area(result.waste_area)} {units}^2 "
        f"({fmt(result.waste_percent, 1)}%) |"
    )
    cost = result.estimated_cost
    if cost is None:
        lines.append("| Estimated material cost | not available (add board prices) |")
    else:
        lines.append(f"| Estimated material cost | ${cost:,.2f} |")
    lines.append("")
    counts = result.board_type_counts()
    if counts:
        lines.append("### Board mix")
        lines.append("")
        for name, count in counts.items():
            lines.append(f"- {count} x {name}")
        lines.append("")
    return lines


def _shelf_steps(bin_: Bin, shelf: Shelf, shelf_number: int, units: str) -> List[str]:
    board = bin_.board
    lines: List[str] = []
    if shelf.height >= board.width - EPS:
        lines.append(
            f"**Use the full board width for strip {shelf_number}.** "
            f"Start at y = {fmt(shelf.y)} {units}. {_grain_instruction(board, units)}"
        )
    else:
        lines.append(
            f"**Rip strip {shelf_number}:** set the rip fence to "
            f"{fmt(shelf.height)} {units}, starting at y = {fmt(shelf.y)} {units}. "
            f"{_grain_instruction(board, units)}"
        )
    lines.append(f"**Crosscut strip {shelf_number}** from left to right:")
    for placement in sorted(shelf.placements, key=lambda item: item.x):
        note = ""
        if placement.width < shelf.height - EPS:
            note = f" Rip the blank to {fmt(placement.width)} {units} after crosscutting."
        if placement.rotated:
            if placement.part.grain == "none" or board.grain == "none":
                note += " Rotated 90 degrees for a better fit."
            else:
                note += " Rotated 90 degrees to honor grain direction."
        lines.append(
            f"- {placement.label}: crosscut {fmt(placement.length)} {units}; "
            f"finished {_part_dims(placement, units)} at "
            f"x = {fmt(placement.x)} {units}, y = {fmt(placement.y)} {units}.{note}"
        )
    remaining_length = board.length - shelf.used
    if remaining_length > EPS:
        lines.append(
            f"- Offcut at the end of strip {shelf_number}: "
            f"{fmt(remaining_length)} {units} long (before kerf)."
        )
    lines.append("")
    return lines


def _board_steps(bin_: Bin, units: str) -> List[str]:
    board = bin_.board
    lines: List[str] = []
    for index, shelf in enumerate(bin_.shelves, start=1):
        lines.extend(_shelf_steps(bin_, shelf, index, units))
    below = board.width - bin_.last_shelf_bottom
    if below > EPS:
        lines.append(
            f"Remaining board width below the strips: about {fmt(below)} {units} "
            f"(before kerf)."
        )
        lines.append("")
    return lines


def _plain_step(line: str) -> str:
    return line.replace("**", "").strip().lstrip("- ").strip()


def _board_markdown(bin_: Bin, units: str) -> List[str]:
    board = bin_.board
    lines = [
        f"## Board {bin_.number} - {board.name} "
        f"({_dims(board.length, board.width, board.thickness, units)})",
        "",
        f"- Board area: {_area(bin_.area)} {units}^2",
        f"- Parts placed: {len(bin_.placements)}",
        f"- Used area: {_area(bin_.used_area)} {units}^2",
        f"- Waste: {_area(bin_.waste_area)} {units}^2 "
        f"({fmt(bin_.waste_percent, 1)}%)",
        f"- Grain: {_grain_phrase(board, units)}.",
        "",
        "### Cutting steps",
        "",
    ]
    lines.extend(_board_steps(bin_, units))
    return lines


def to_markdown(result: OptimizationResult, explanation: Optional[str] = None) -> str:
    units = result.project.units
    lines = [
        "# Cut List Plan",
        "",
        "Generated locally by **woodcut**.",
        "",
        f"- Units: `{units}`",
        f"- Kerf: `{fmt(result.project.kerf)} {units}`",
        "",
    ]
    lines.extend(_summary_markdown(result))
    for bin_ in result.bins:
        lines.extend(_board_markdown(bin_, units))

    if result.unplaced:
        lines.extend(["## Unplaced parts", ""])
        for item in result.unplaced:
            lines.append(
                f"- {item.label}: {_dims(item.part.length, item.part.width, item.part.thickness, units)} "
                f"- {item.reason}."
            )
        lines.append("")

    lines.extend(["## Tradeoffs", ""])
    for item in local_tradeoffs(result):
        lines.append(f"- {item}")
    lines.append("")

    if explanation:
        lines.extend(["## AI explanation", "", explanation.strip(), ""])

    lines.extend(
        [
            "> Always verify measurements against your stock and machine before cutting. "
            "Dimensions above are finished sizes; the kerf is the material removed by the blade.",
            "",
        ]
    )
    return "\n".join(lines)


def _placement_dict(
    placement: Placement, shelf_index: int, shelf_y: float, units: str
) -> Dict[str, Any]:
    return {
        "label": placement.label,
        "part": placement.part.name,
        "length": placement.part.length,
        "width": placement.part.width,
        "thickness": placement.part.thickness,
        "placed_length": placement.length,
        "placed_width": placement.width,
        "x": placement.x,
        "y": placement.y,
        "shelf": shelf_index,
        "shelf_y": shelf_y,
        "rotated": placement.rotated,
        "grain": placement.part.grain,
        "material": placement.part.material,
        "units": units,
    }


def to_dict(result: OptimizationResult, explanation: Optional[str] = None) -> Dict[str, Any]:
    units = result.project.units
    boards: List[Dict[str, Any]] = []
    for bin_ in result.bins:
        placements: List[Dict[str, Any]] = []
        shelves: List[Dict[str, Any]] = []
        for shelf_index, shelf in enumerate(bin_.shelves, start=1):
            shelves.append(
                {
                    "number": shelf_index,
                    "y": shelf.y,
                    "height": shelf.height,
                    "used_length": shelf.used,
                    "remaining_length": shelf.remaining(bin_.board.length),
                }
            )
            for placement in shelf.placements:
                placements.append(
                    _placement_dict(placement, shelf_index, shelf.y, units)
                )
        boards.append(
            {
                "number": bin_.number,
                "name": bin_.board.name,
                "length": bin_.board.length,
                "width": bin_.board.width,
                "thickness": bin_.board.thickness,
                "grain": bin_.board.grain,
                "price": bin_.board.price,
                "area": bin_.area,
                "used_area": bin_.used_area,
                "waste_area": bin_.waste_area,
                "waste_percent": bin_.waste_percent,
                "shelves": shelves,
                "placements": placements,
                "steps": [
                    _plain_step(line)
                    for line in _board_steps(bin_, units)
                    if line.strip()
                ],
            }
        )

    data: Dict[str, Any] = {
        "generator": "woodcut",
        "units": units,
        "kerf": result.project.kerf,
        "objective": result.objective,
        "strategy": result.strategy,
        "summary": {
            "part_count": result.part_count,
            "packed_count": result.packed_count,
            "unplaced_count": result.unplaced_count,
            "board_count": result.board_count,
            "board_area": result.board_area,
            "part_area": result.part_area,
            "packed_area": result.packed_area,
            "waste_area": result.waste_area,
            "waste_percent": result.waste_percent,
            "estimated_cost": result.estimated_cost,
            "board_type_counts": result.board_type_counts(),
            "objective": result.objective,
            "strategy": result.strategy,
        },
        "boards": boards,
        "unplaced": [
            {
                "label": item.label,
                "part": item.part.name,
                "length": item.part.length,
                "width": item.part.width,
                "thickness": item.part.thickness,
                "grain": item.part.grain,
                "reason": item.reason,
                "units": units,
            }
            for item in result.unplaced
        ],
        "tradeoffs": local_tradeoffs(result),
    }
    if explanation:
        data["explanation"] = explanation.strip()
    return data


def to_json(result: OptimizationResult, explanation: Optional[str] = None) -> str:
    return json.dumps(to_dict(result, explanation), indent=2, ensure_ascii=False) + "\n"
