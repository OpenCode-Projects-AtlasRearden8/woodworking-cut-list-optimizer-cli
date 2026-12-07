import random
from pathlib import Path

import pytest

from woodcut.models import Board, Part, Project, load_project
from woodcut.optimizer import EPS, candidate_orientations, optimize


def _overlap(start_a, end_a, start_b, end_b):
    return start_a < end_b - EPS and start_b < end_a - EPS


def assert_plan_is_physically_valid(result):
    project = result.project
    eps = 1e-7
    assert result.packed_count + result.unplaced_count == result.part_count

    counts = {}
    for bin_ in result.bins:
        board = bin_.board
        counts[board.name] = counts.get(board.name, 0) + 1
        assert bin_.number >= 1
        assert bin_.shelves
        for shelf in bin_.shelves:
            assert shelf.height > 0
            assert shelf.used <= board.length + eps
            for placement in shelf.placements:
                assert placement.y == pytest.approx(shelf.y)
                assert placement.width <= shelf.height + eps
                assert placement.x >= -eps
                assert placement.y >= -eps
                assert placement.x + placement.length <= board.length + eps
                assert placement.y + placement.width <= board.width + eps
                assert abs(placement.part.thickness - board.thickness) <= eps
                options = {
                    (round(length, 9), round(width, 9))
                    for length, width, _ in _orientations(placement.part, board)
                }
                assert (round(placement.length, 9), round(placement.width, 9)) in options

        placements = bin_.placements
        for index, first in enumerate(placements):
            for second in placements[index + 1 :]:
                x_overlap = _overlap(
                    first.x,
                    first.x + first.length,
                    second.x,
                    second.x + second.length,
                )
                y_overlap = _overlap(
                    first.y,
                    first.y + first.width,
                    second.y,
                    second.y + second.width,
                )
                assert not (x_overlap and y_overlap), (
                    f"Placements overlap on board {bin_.number}: "
                    f"{first.label} and {second.label}"
                )
                if y_overlap:
                    gap = abs(second.x - (first.x + first.length))
                    if second.x < first.x:
                        gap = abs(first.x - (second.x + second.length))
                    assert gap >= bin_.kerf - eps
                else:
                    gap = abs(second.y - (first.y + first.width))
                    if second.y < first.y:
                        gap = abs(first.y - (second.y + second.width))
                    assert gap >= bin_.kerf - eps

    for board in project.boards:
        if board.quantity is not None:
            assert counts.get(board.name, 0) <= board.quantity


def _orientations(part, board):
    return candidate_orientations(part, board)


@pytest.mark.parametrize(
    "project",
    [
        load_project(Path(__file__).resolve().parents[1] / "examples" / "parts.json"),
        Project(
            parts=[
                Part(name="Wide rail", length=20, width=12, thickness=1, grain="width"),
                Part(name="Long rail", length=36, width=4, thickness=1, quantity=2),
                Part(name="Panel", length=24, width=18, thickness=0.5, grain="none"),
            ],
            boards=[
                Board(name="Crossgrain", length=48, width=24, thickness=1, grain="width", quantity=2),
                Board(name="Thin", length=48, width=24, thickness=0.5, quantity=1),
            ],
            kerf=0.25,
            units="in",
        ),
        Project(
            parts=[
                Part(name="Square", length=8, width=8, thickness=1, quantity=5),
                Part(name="Strip", length=40, width=2, thickness=1, quantity=3, grain="length"),
            ],
            boards=[
                Board(name="Offcut", length=24, width=12, thickness=1, quantity=3),
                Board(name="Full sheet", length=96, width=48, thickness=1, quantity=1),
            ],
            kerf=0.0,
            units="cm",
        ),
    ],
)
def test_plans_are_physically_sensible(project):
    for objective in ("waste", "cost"):
        assert_plan_is_physically_valid(optimize(project, objective=objective))


def test_seeded_random_projects_are_physically_valid():
    rng = random.Random(20261207)
    grains = ("length", "width", "none")
    for _ in range(30):
        boards = [
            Board(
                name=f"B{index}",
                length=rng.choice((24, 48, 96)),
                width=rng.choice((12, 18, 24, 48)),
                thickness=rng.choice((0.5, 0.75, 1.0)),
                quantity=rng.choice((None, 1, 2, 5)),
                price=rng.choice((None, 10.0, 20.0, 40.0)),
                grain=rng.choice(grains),
            )
            for index in range(rng.randint(1, 3))
        ]
        parts = [
            Part(
                name=f"P{index}",
                length=rng.randint(4, 60),
                width=rng.randint(2, 20),
                thickness=rng.choice((0.5, 0.75, 1.0)),
                quantity=rng.randint(1, 4),
                grain=rng.choice(grains),
            )
            for index in range(rng.randint(1, 8))
        ]
        project = Project(
            parts=parts,
            boards=boards,
            kerf=rng.choice((0.0, 0.0625, 0.125, 0.25)),
            units="in",
        )
        assert_plan_is_physically_valid(optimize(project, objective="waste"))
        assert_plan_is_physically_valid(optimize(project, objective="cost"))
