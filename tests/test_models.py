import json

import pytest

from woodcut.models import (
    Board,
    Part,
    Project,
    ValidationError,
    load_project,
    project_from_mapping,
)


def test_part_normalizes_values_and_aliases():
    part = Part(
        name="  Apron  ",
        length="42",
        width=4.0,
        thickness="0.75",
        quantity="2",
        grain="long",
        material="  walnut  ",
    )
    assert part.name == "Apron"
    assert part.length == 42.0
    assert part.quantity == 2
    assert part.grain == "length"
    assert part.material == "walnut"
    assert part.area == 168.0


def test_part_rejects_nonpositive_dimensions():
    with pytest.raises(ValidationError, match="greater than zero"):
        Part(name="Bad", length=0, width=4, thickness=1)
    with pytest.raises(ValidationError, match="greater than zero"):
        Part(name="Bad", length=-2, width=4, thickness=1)


def test_part_rejects_unknown_grain():
    with pytest.raises(ValidationError, match="part grain"):
        Part(name="Bad", length=2, width=4, thickness=1, grain="diagonal")


def test_board_unlimited_quantity_and_price():
    board = Board(
        name="Plywood",
        length=96,
        width=48,
        thickness=0.75,
        quantity="unlimited",
        price="65.50",
        grain="width",
    )
    assert board.quantity is None
    assert board.price == 65.5
    assert board.grain == "width"
    assert board.area == 4608.0
    assert board.unit_cost == 65.5


def test_project_requires_parts_boards_and_unique_names():
    part = Part(name="Seat", length=48, width=12, thickness=0.75)
    board = Board(name="Stock", length=96, width=12, thickness=0.75)
    project = Project(parts=[part], boards=[board], kerf=0.125, units="in")
    assert project.part_count == 1

    with pytest.raises(ValidationError, match="at least one part"):
        Project(parts=[], boards=[board])
    with pytest.raises(ValidationError, match="at least one board"):
        Project(parts=[part], boards=[])
    with pytest.raises(ValidationError, match="unique"):
        Project(parts=[part], boards=[board, board])


def test_project_from_mapping_and_load(tmp_path):
    data = {
        "units": "cm",
        "kerf": 0.3,
        "parts": [
            {
                "name": "Side",
                "length": 80,
                "width": 30,
                "thickness": 1.8,
                "quantity": 2,
                "grain": "length",
            }
        ],
        "boards": [
            {
                "name": "Pine",
                "length": 200,
                "width": 60,
                "thickness": 1.8,
                "quantity": 1,
                "price": 20,
            }
        ],
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    project = load_project(path)
    assert project.units == "cm"
    assert project.kerf == 0.3
    assert project.parts[0].quantity == 2
    assert project.boards[0].price == 20
    assert project.source == str(path)


def test_project_mapping_reports_field_context():
    with pytest.raises(ValidationError, match=r"parts\[0\].*part length"):
        project_from_mapping(
            {
                "parts": [{"name": "Bad", "length": 0, "width": 1, "thickness": 1}],
                "boards": [{"name": "B", "length": 10, "width": 10, "thickness": 1}],
            }
        )


def test_load_project_reports_bad_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="not valid JSON"):
        load_project(path)
