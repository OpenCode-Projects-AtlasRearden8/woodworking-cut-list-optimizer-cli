import pytest

from woodcut.models import Board, Part, Project
from woodcut.optimizer import candidate_orientations, optimize


def make_project(parts, boards, kerf=0.0, units="in"):
    return Project(parts=parts, boards=boards, kerf=kerf, units=units)


def test_packs_two_parts_into_one_board():
    part = Part(name="Side", length=10, width=5, thickness=1, quantity=2, grain="none")
    board = Board(name="Stock", length=96, width=12, thickness=1)
    result = optimize(make_project([part], [board]))

    assert result.board_count == 1
    assert result.packed_count == 2
    assert result.unplaced_count == 0
    placements = result.bins[0].placements
    assert [placement.x for placement in placements] == [0.0, 10.0]
    assert result.packed_area == 100.0
    assert result.board_area == 1152.0
    assert result.waste_area == 1052.0
    assert result.estimated_cost is None


def test_kerf_is_reserved_between_cuts():
    parts = [Part(name="Rail", length=6, width=5, thickness=1, quantity=2)]
    board = Board(name="Stock", length=13, width=5, thickness=1)

    snug = optimize(make_project(parts, [board], kerf=1.0))
    assert snug.board_count == 1
    assert snug.bins[0].placements[1].x == 7.0

    loose = optimize(make_project(parts, [board], kerf=2.0))
    assert loose.board_count == 2
    assert loose.unplaced_count == 0


def test_grain_direction_rejects_only_the_bad_rotation():
    part = Part(name="Door rail", length=4, width=8, thickness=1, grain="length")
    board = Board(name="Stock", length=10, width=5, thickness=1, grain="length")
    result = optimize(make_project([part], [board]))

    assert result.board_count == 0
    assert result.unplaced_count == 1
    assert "grain" in result.unplaced[0].reason


def test_grain_width_rotates_part_to_follow_board_grain():
    part = Part(name="Door rail", length=4, width=8, thickness=1, grain="width")
    board = Board(name="Stock", length=10, width=5, thickness=1, grain="length")
    result = optimize(make_project([part], [board]))

    assert result.unplaced_count == 0
    placement = result.bins[0].placements[0]
    assert placement.rotated is True
    assert placement.length == 8.0
    assert placement.width == 4.0


def test_board_grain_running_across_width_is_honored():
    part = Part(name="Rail", length=4, width=8, thickness=1, grain="length")
    board = Board(name="Stock", length=10, width=5, thickness=1, grain="width")
    result = optimize(make_project([part], [board]))

    assert result.unplaced_count == 0
    placement = result.bins[0].placements[0]
    assert placement.rotated is True
    assert placement.length == 8.0
    assert placement.width == 4.0


def test_candidate_orientations_deduplicates_squares():
    part = Part(name="Square", length=4, width=4, thickness=1, grain="none")
    board = Board(name="Stock", length=10, width=10, thickness=1)
    assert candidate_orientations(part, board) == [(4.0, 4.0, False)]


def test_thickness_must_match():
    part = Part(name="Panel", length=5, width=5, thickness=0.75)
    board = Board(name="Stock", length=10, width=10, thickness=1.0)
    result = optimize(make_project([part], [board]))
    assert result.unplaced_count == 1
    assert "thickness" in result.unplaced[0].reason


def test_board_supply_exhaustion_is_reported():
    part = Part(name="Panel", length=8, width=8, thickness=1, quantity=2)
    board = Board(name="Stock", length=10, width=10, thickness=1, quantity=1)
    result = optimize(make_project([part], [board]))
    assert result.packed_count == 1
    assert result.unplaced_count == 1
    assert "exhausted" in result.unplaced[0].reason


def test_uses_cheapest_board_that_fits():
    part = Part(name="Panel", length=15, width=8, thickness=1)
    small = Board(name="Small", length=20, width=10, thickness=1, price=5, quantity=5)
    large = Board(name="Large", length=20, width=20, thickness=1, price=8, quantity=5)
    result = optimize(make_project([part], [small, large]))
    assert result.board_count == 1
    assert result.bins[0].board.name == "Small"
    assert result.estimated_cost == 5.0


def test_strategy_search_uses_one_large_board_when_it_reduces_waste():
    part = Part(name="Panel", length=8, width=5, thickness=1, quantity=2)
    small = Board(name="Small", length=10, width=5, thickness=1, quantity=1)
    large = Board(name="Large", length=20, width=5, thickness=1, quantity=1)
    result = optimize(make_project([part], [small, large]))
    assert result.board_count == 1
    assert result.bins[0].board.name == "Large"
    assert result.unplaced_count == 0
    assert result.strategy == "largest-board-first"


def test_uses_multiple_board_types_when_supply_requires_it():
    part = Part(name="Panel", length=8, width=5, thickness=1, quantity=3)
    small = Board(name="Small", length=10, width=5, thickness=1, quantity=1)
    large = Board(name="Large", length=20, width=5, thickness=1, quantity=1)
    result = optimize(make_project([part], [small, large]))
    assert result.board_count == 2
    assert {bin_.board.name for bin_ in result.bins} == {"Small", "Large"}
    assert result.unplaced_count == 0


def test_cost_objective_can_prefer_more_boards_but_less_money():
    part = Part(name="Panel", length=15, width=8, thickness=1, quantity=2)
    small = Board(name="Small", length=20, width=10, thickness=1, price=5, quantity=2)
    large = Board(name="Large", length=20, width=20, thickness=1, price=20, quantity=1)
    project = make_project([part], [small, large])

    waste_result = optimize(project, objective="waste")
    assert waste_result.board_count == 1
    assert waste_result.bins[0].board.name == "Large"
    assert waste_result.estimated_cost == 20.0

    cost_result = optimize(project, objective="cost")
    assert cost_result.board_count == 2
    assert all(bin_.board.name == "Small" for bin_ in cost_result.bins)
    assert cost_result.estimated_cost == 10.0
    assert cost_result.objective == "cost"


def test_invalid_objective_is_rejected():
    part = Part(name="Panel", length=8, width=5, thickness=1)
    board = Board(name="Stock", length=10, width=10, thickness=1)
    with pytest.raises(ValueError, match="objective"):
        optimize(make_project([part], [board]), objective="speed")


def test_part_larger_than_any_board_is_reported():
    part = Part(name="Top", length=100, width=10, thickness=1)
    board = Board(name="Stock", length=96, width=12, thickness=1)
    result = optimize(make_project([part], [board]))
    assert result.unplaced_count == 1
    assert "larger" in result.unplaced[0].reason


def test_kerf_override_argument():
    part = Part(name="Rail", length=6, width=5, thickness=1, quantity=2)
    board = Board(name="Stock", length=13, width=5, thickness=1)
    project = make_project([part], [board], kerf=0.0)
    result = optimize(project, kerf=2.0)
    assert result.board_count == 2
    assert result.project.kerf == 2.0
    assert project.kerf == 0.0


def test_result_area_accounting_and_rotated_parts():
    part = Part(name="Rail", length=4, width=8, thickness=1, grain="width")
    board = Board(name="Stock", length=10, width=5, thickness=1)
    result = optimize(make_project([part], [board]))
    assert result.part_area == pytest.approx(32.0)
    assert result.packed_area == pytest.approx(32.0)
    assert result.waste_percent == pytest.approx(36.0)


def test_bottom_shelf_can_grow_to_accept_a_wider_part():
    parts = [
        Part(name="Stretcher", length=36, width=3, thickness=1, grain="length"),
        Part(name="Leg", length=30, width=3.5, thickness=1, quantity=4, grain="length"),
    ]
    board = Board(name="Stock", length=96, width=12, thickness=1, grain="length")
    result = optimize(make_project(parts, [board], kerf=0.125))

    assert result.board_count == 1
    assert result.unplaced_count == 0
    first_shelf = result.bins[0].shelves[0]
    assert first_shelf.height == 3.5
    labels = [placement.label for placement in first_shelf.placements]
    assert labels == ["Stretcher", "Leg #1"]
