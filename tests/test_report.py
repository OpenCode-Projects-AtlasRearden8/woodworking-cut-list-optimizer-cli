import json

from woodcut.models import Board, Part, Project
from woodcut.optimizer import optimize
from woodcut.report import fmt, local_tradeoffs, to_dict, to_json, to_markdown


def sample_result():
    project = Project(
        parts=[
            Part(name="Seat", length=48, width=12, thickness=0.75, grain="length"),
            Part(
                name="Rail",
                length=20,
                width=4,
                thickness=0.75,
                quantity=2,
                grain="length",
            ),
        ],
        boards=[
            Board(
                name="Pine",
                length=96,
                width=24,
                thickness=0.75,
                quantity=2,
                price=50,
                grain="length",
            )
        ],
        kerf=0.125,
        units="in",
    )
    return optimize(project)


def test_fmt_trims_trailing_zeros():
    assert fmt(12.0) == "12"
    assert fmt(0.125) == "0.125"
    assert fmt(0.750) == "0.75"
    assert fmt(12.3456, 2) == "12.35"


def test_markdown_contains_summary_boards_steps_and_tradeoffs():
    text = to_markdown(sample_result())

    assert text.startswith("# Cut List Plan")
    assert "## Summary" in text
    assert "| Boards to buy | 1 |" in text
    assert "| Estimated material cost | $50.00 |" in text
    assert "## Board 1 - Pine" in text
    assert "### Cutting steps" in text
    assert "**Rip strip 1:**" in text
    assert "**Crosscut strip 1**" in text
    assert "Seat" in text
    assert "Rail #1" in text
    assert "## Tradeoffs" in text
    assert "Always verify measurements" in text


def test_markdown_includes_explanation_when_supplied():
    text = to_markdown(sample_result(), explanation="This mix keeps waste low.")
    assert "## AI explanation" in text
    assert "This mix keeps waste low." in text


def test_json_round_trip_and_structure():
    text = to_json(sample_result())
    data = json.loads(text)
    assert data["generator"] == "woodcut"
    assert data["units"] == "in"
    assert data["kerf"] == 0.125
    assert data["summary"]["board_count"] == 1
    assert data["summary"]["estimated_cost"] == 50.0
    assert len(data["boards"]) == 1
    assert len(data["boards"][0]["placements"]) == 3
    assert data["boards"][0]["placements"][0]["units"] == "in"
    assert data["unplaced"] == []
    assert data["tradeoffs"]


def test_unplaced_parts_appear_in_markdown_and_json():
    project = Project(
        parts=[Part(name="Top", length=100, width=10, thickness=1)],
        boards=[Board(name="Stock", length=96, width=12, thickness=1)],
    )
    result = optimize(project)
    markdown = to_markdown(result)
    assert "## Unplaced parts" in markdown
    assert "larger" in markdown

    data = to_dict(result)
    assert data["unplaced"][0]["label"] == "Top"
    assert "larger" in data["unplaced"][0]["reason"]


def test_local_tradeoffs_flags_zero_kerf_and_unplaced():
    zero_kerf = Project(
        parts=[Part(name="A", length=10, width=5, thickness=1)],
        boards=[Board(name="B", length=20, width=10, thickness=1)],
        kerf=0.0,
    )
    items = local_tradeoffs(optimize(zero_kerf))
    assert any("Kerf is set to zero" in item for item in items)

    unplaced = Project(
        parts=[Part(name="A", length=100, width=50, thickness=1)],
        boards=[Board(name="B", length=20, width=10, thickness=1)],
    )
    items = local_tradeoffs(optimize(unplaced))
    assert any("could not be placed" in item for item in items)
    assert any("incomplete" in item for item in items)


def test_grain_wording_for_crossgrain_boards():
    project = Project(
        parts=[Part(name="Rail", length=12, width=20, thickness=1, grain="length")],
        boards=[
            Board(
                name="Crossgrain",
                length=96,
                width=24,
                thickness=1,
                grain="width",
            )
        ],
        kerf=0.125,
        units="in",
    )
    result = optimize(project)
    text = to_markdown(result)
    assert "- Grain: runs across the 24 in width." in text
    assert "Keep the grain running across the 24 in board width." in text
    assert "runs along the 96 in length" not in text


def test_json_includes_human_readable_board_steps():
    data = to_dict(sample_result())
    steps = data["boards"][0]["steps"]
    assert isinstance(steps, list)
    assert any("Rip strip" in step or "full board width" in step for step in steps)
    assert any("Seat" in step for step in steps)
    assert all("**" not in step for step in steps)


def test_json_records_objective_and_strategy():
    data = to_dict(sample_result())
    assert data["objective"] == "waste"
    assert data["strategy"]
    assert data["summary"]["objective"] == "waste"
    assert data["summary"]["strategy"] == data["strategy"]


def test_rotation_note_distinguishes_grain_from_fit():
    free = Project(
        parts=[Part(name="Free", length=4, width=8, thickness=1, grain="none")],
        boards=[Board(name="Stock", length=10, width=5, thickness=1, grain="length")],
        kerf=0.125,
        units="in",
    )
    free_text = to_markdown(optimize(free))
    assert "Rotated 90 degrees for a better fit." in free_text
    assert "Rotated 90 degrees to honor grain direction." not in free_text

    grain = Project(
        parts=[Part(name="Grain", length=4, width=8, thickness=1, grain="width")],
        boards=[Board(name="Stock", length=10, width=5, thickness=1, grain="length")],
        kerf=0.125,
        units="in",
    )
    grain_text = to_markdown(optimize(grain))
    assert "Rotated 90 degrees to honor grain direction." in grain_text
    assert "Rotated 90 degrees for a better fit." not in grain_text
