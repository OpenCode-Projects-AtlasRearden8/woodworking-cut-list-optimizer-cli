"""Greedy shelf packing for rectangular woodworking parts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .models import Board, Part, Project

EPS = 1e-9


@dataclass
class Placement:
    part: Part
    label: str
    x: float
    y: float
    length: float
    width: float
    rotated: bool

    @property
    def area(self) -> float:
        return self.length * self.width


@dataclass
class Shelf:
    y: float
    height: float
    used: float = 0.0
    placements: List[Placement] = field(default_factory=list)

    def remaining(self, board_length: float) -> float:
        return max(0.0, board_length - self.used)


@dataclass
class Bin:
    board: Board
    number: int
    kerf: float
    shelves: List[Shelf] = field(default_factory=list)

    @property
    def area(self) -> float:
        return self.board.length * self.board.width

    @property
    def placements(self) -> List[Placement]:
        return [placement for shelf in self.shelves for placement in shelf.placements]

    @property
    def used_area(self) -> float:
        return sum(placement.area for placement in self.placements)

    @property
    def waste_area(self) -> float:
        return max(0.0, self.area - self.used_area)

    @property
    def waste_percent(self) -> float:
        if self.area <= 0:
            return 0.0
        return 100.0 * self.waste_area / self.area

    @property
    def last_shelf_bottom(self) -> float:
        if not self.shelves:
            return 0.0
        return max(shelf.y + shelf.height for shelf in self.shelves)


@dataclass
class Unplaced:
    part: Part
    label: str
    reason: str


@dataclass
class OptimizationResult:
    project: Project
    bins: List[Bin]
    unplaced: List[Unplaced]

    @property
    def part_count(self) -> int:
        return self.project.part_count

    @property
    def packed_count(self) -> int:
        return sum(len(bin_.placements) for bin_ in self.bins)

    @property
    def unplaced_count(self) -> int:
        return len(self.unplaced)

    @property
    def board_count(self) -> int:
        return len(self.bins)

    @property
    def board_area(self) -> float:
        return sum(bin_.area for bin_ in self.bins)

    @property
    def part_area(self) -> float:
        return sum(part.area * part.quantity for part in self.project.parts)

    @property
    def packed_area(self) -> float:
        return sum(bin_.used_area for bin_ in self.bins)

    @property
    def waste_area(self) -> float:
        return max(0.0, self.board_area - self.packed_area)

    @property
    def waste_percent(self) -> float:
        if self.board_area <= 0:
            return 0.0
        return 100.0 * self.waste_area / self.board_area

    @property
    def estimated_cost(self) -> Optional[float]:
        total = 0.0
        for bin_ in self.bins:
            if bin_.board.price is None:
                return None
            total += bin_.board.price
        return total

    def board_type_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for bin_ in self.bins:
            counts[bin_.board.name] = counts.get(bin_.board.name, 0) + 1
        return counts


def _fits(length: float, width: float, board: Board) -> bool:
    return length <= board.length + EPS and width <= board.width + EPS


def candidate_orientations(part: Part, board: Board) -> List[Tuple[float, float, bool]]:
    """Return ``(along_length, along_width, rotated)`` options that honor grain."""

    length, width = part.length, part.width
    if part.grain == "none" or board.grain == "none":
        options = [(length, width, False), (width, length, True)]
    elif board.grain == "length":
        if part.grain == "length":
            options = [(length, width, False)]
        else:
            options = [(width, length, True)]
    else:  # board grain runs across the board width
        if part.grain == "length":
            options = [(width, length, True)]
        else:
            options = [(length, width, False)]

    deduped: List[Tuple[float, float, bool]] = []
    seen = set()
    for along_length, along_width, rotated in options:
        key = (round(along_length, 9), round(along_width, 9))
        if key in seen:
            continue
        seen.add(key)
        deduped.append((along_length, along_width, rotated))
    return deduped


def _fits_with_grain(part: Part, board: Board) -> bool:
    return any(
        _fits(along_length, along_width, board)
        for along_length, along_width, _ in candidate_orientations(part, board)
    )


def _fits_ignoring_grain(part: Part, board: Board) -> bool:
    direct = _fits(part.length, part.width, board)
    rotated = _fits(part.width, part.length, board)
    return direct or rotated


def _place_on_shelf(
    bin_: Bin,
    shelf: Shelf,
    part: Part,
    label: str,
    along_length: float,
    along_width: float,
    rotated: bool,
) -> Placement:
    gap = bin_.kerf if shelf.placements else 0.0
    start = shelf.used + gap
    placement = Placement(
        part=part,
        label=label,
        x=start,
        y=shelf.y,
        length=along_length,
        width=along_width,
        rotated=rotated,
    )
    shelf.placements.append(placement)
    shelf.used = start + along_length
    shelf.height = max(shelf.height, along_width)
    return placement


def _start_new_shelf(bin_: Bin, part: Part, label: str, along_length: float, along_width: float, rotated: bool) -> Placement:
    if bin_.shelves:
        y = bin_.last_shelf_bottom + bin_.kerf
    else:
        y = 0.0
    shelf = Shelf(y=y, height=along_width)
    bin_.shelves.append(shelf)
    placement = Placement(
        part=part,
        label=label,
        x=0.0,
        y=y,
        length=along_length,
        width=along_width,
        rotated=rotated,
    )
    shelf.placements.append(placement)
    shelf.used = along_length
    return placement


def optimize(project: Project, kerf: Optional[float] = None) -> OptimizationResult:
    """Pack every part into the available boards, minimizing boards/waste greedily."""

    if kerf is not None:
        project = Project(
            parts=project.parts,
            boards=project.boards,
            kerf=kerf,
            units=project.units,
            source=project.source,
        )

    instances: List[Tuple[Part, str]] = []
    for part in project.parts:
        for instance in range(1, part.quantity + 1):
            instances.append((part, part.label(instance)))
    instances.sort(
        key=lambda item: (
            -item[0].area,
            -max(item[0].length, item[0].width),
            item[1],
        )
    )

    bins: List[Bin] = []
    unplaced: List[Unplaced] = []
    board_pairs = list(enumerate(project.boards))
    created = {index: 0 for index, _ in board_pairs}

    for part, label in instances:
        matching = [
            (index, board)
            for index, board in board_pairs
            if abs(board.thickness - part.thickness) <= EPS
        ]
        if not matching:
            unplaced.append(
                Unplaced(
                    part,
                    label,
                    "no board with a matching thickness is available",
                )
            )
            continue

        closest = None
        for bin_ in bins:
            if abs(bin_.board.thickness - part.thickness) > EPS:
                continue
            last_shelf_index = len(bin_.shelves) - 1
            for shelf_index, shelf in enumerate(bin_.shelves):
                for along_length, along_width, rotated in candidate_orientations(
                    part, bin_.board
                ):
                    growth = max(0.0, along_width - shelf.height)
                    if growth > EPS:
                        # Only the bottom-most shelf can grow without moving
                        # placements that are already below it.
                        if shelf_index != last_shelf_index:
                            continue
                        if shelf.y + along_width > bin_.board.width + EPS:
                            continue
                    gap = bin_.kerf if shelf.placements else 0.0
                    end = shelf.used + gap + along_length
                    if end > bin_.board.length + EPS:
                        continue
                    score = (
                        growth,
                        max(0.0, shelf.height - along_width),
                        bin_.board.length - end,
                        bin_.number,
                        shelf_index,
                    )
                    if closest is None or score < closest[0]:
                        closest = (
                            score,
                            bin_,
                            shelf,
                            along_length,
                            along_width,
                            rotated,
                        )

        if closest is not None:
            _, bin_, shelf, along_length, along_width, rotated = closest
            _place_on_shelf(
                bin_,
                shelf,
                part,
                label,
                along_length,
                along_width,
                rotated,
            )
            continue

        new_shelf = None
        for bin_ in bins:
            if abs(bin_.board.thickness - part.thickness) > EPS:
                continue
            for along_length, along_width, rotated in candidate_orientations(
                part, bin_.board
            ):
                if along_length > bin_.board.length + EPS:
                    continue
                y = 0.0 if not bin_.shelves else bin_.last_shelf_bottom + bin_.kerf
                if y + along_width > bin_.board.width + EPS:
                    continue
                score = (
                    along_width,
                    bin_.board.length - along_length,
                    bin_.number,
                )
                if new_shelf is None or score < new_shelf[0]:
                    new_shelf = (
                        score,
                        bin_,
                        along_length,
                        along_width,
                        rotated,
                    )

        if new_shelf is not None:
            _, bin_, along_length, along_width, rotated = new_shelf
            _start_new_shelf(
                bin_, part, label, along_length, along_width, rotated
            )
            continue

        new_board = None
        for index, board in matching:
            if board.quantity is not None and created[index] >= board.quantity:
                continue
            for along_length, along_width, rotated in candidate_orientations(
                part, board
            ):
                if not _fits(along_length, along_width, board):
                    continue
                score = (board.unit_cost, board.area, index)
                if new_board is None or score < new_board[0]:
                    new_board = (
                        score,
                        index,
                        board,
                        along_length,
                        along_width,
                        rotated,
                    )

        if new_board is not None:
            _, index, board, along_length, along_width, rotated = new_board
            created[index] += 1
            bin_ = Bin(
                board=board,
                number=len(bins) + 1,
                kerf=project.kerf,
            )
            bins.append(bin_)
            _start_new_shelf(
                bin_, part, label, along_length, along_width, rotated
            )
            continue

        if not any(_fits_ignoring_grain(part, board) for _, board in matching):
            reason = "part is larger than every board with a matching thickness"
        elif not any(_fits_with_grain(part, board) for _, board in matching):
            reason = (
                "the required grain direction does not fit any board "
                "with a matching thickness"
            )
        else:
            reason = "the available supply of matching boards is exhausted"
        unplaced.append(Unplaced(part, label, reason))

    return OptimizationResult(project=project, bins=bins, unplaced=unplaced)
