import json

import pytest

import woodcut.cli as cli
from woodcut.explain import ExplainError


def write_project(tmp_path, parts=None, boards=None, kerf=0.125, units="in"):
    data = {
        "units": units,
        "kerf": kerf,
        "parts": parts
        or [
            {
                "name": "Seat",
                "length": 48,
                "width": 12,
                "thickness": 0.75,
                "quantity": 1,
                "grain": "length",
            },
            {
                "name": "Rail",
                "length": 20,
                "width": 4,
                "thickness": 0.75,
                "quantity": 2,
                "grain": "length",
            },
        ],
        "boards": boards
        or [
            {
                "name": "Pine",
                "length": 96,
                "width": 24,
                "thickness": 0.75,
                "quantity": 2,
                "price": 50,
                "grain": "length",
            }
        ],
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_cli_reads_json_and_prints_markdown(tmp_path, capsys):
    path = write_project(tmp_path)
    assert cli.main(["--input", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("# Cut List Plan")
    assert "## Summary" in captured.out
    assert captured.err == ""


def test_cli_writes_json_file(tmp_path, capsys):
    path = write_project(tmp_path)
    output = tmp_path / "plan.json"
    assert (
        cli.main(["--input", str(path), "--format", "json", "--output", str(output)])
        == 0
    )
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["summary"]["board_count"] == 1
    assert "wrote" in capsys.readouterr().err


def test_cli_accepts_inline_specs(capsys):
    code = cli.main(
        [
            "--part",
            "Seat:48x12x0.75:1:length:walnut",
            "--part",
            "Rail:20x4x0.75:2:length:walnut",
            "--board",
            "Pine:96x24x0.75:2:50:length",
            "--kerf",
            "0.125",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "Seat" in out
    assert "Pine" in out


def test_cli_returns_two_for_unplaced_parts(tmp_path, capsys):
    path = write_project(
        tmp_path,
        parts=[
            {
                "name": "Oversized top",
                "length": 100,
                "width": 10,
                "thickness": 0.75,
            }
        ],
        boards=[
            {
                "name": "Pine",
                "length": 96,
                "width": 12,
                "thickness": 0.75,
            }
        ],
    )
    assert cli.main(["--input", str(path)]) == 2
    captured = capsys.readouterr()
    assert "## Unplaced parts" in captured.out
    assert "could not be placed" in captured.err


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--part", "broken", "--board", "B:10x10x1"], "invalid --part"),
        (["--board", "B:10x10x1"], "at least one --part"),
        (["--part", "A:10x10x1"], "at least one --board"),
        (["--input", "x.json", "--part", "A:10x10x1"], "either --input"),
    ],
)
def test_cli_reports_bad_arguments(tmp_path, capsys, argv, message):
    if "--input" in argv:
        argv[argv.index("--input") + 1] = str(write_project(tmp_path))
    assert cli.main(argv) == 1
    assert message in capsys.readouterr().err


def test_cli_reports_unwritable_output(tmp_path, capsys):
    path = write_project(tmp_path)
    output = tmp_path / "missing" / "plan.md"
    assert cli.main(["--input", str(path), "--output", str(output)]) == 1
    assert "cannot write" in capsys.readouterr().err


def test_cli_optional_explanation_success(tmp_path, capsys, monkeypatch):
    path = write_project(tmp_path)
    monkeypatch.setattr(
        cli, "request_explanation", lambda result, config: "A wider board cuts waste."
    )
    assert cli.main(["--input", str(path), "--explain"]) == 0
    out = capsys.readouterr().out
    assert "## AI explanation" in out
    assert "A wider board cuts waste." in out


def test_cli_explanation_failure_is_nonfatal(tmp_path, capsys, monkeypatch):
    path = write_project(tmp_path)

    def boom(result, config):
        raise ExplainError("Ollama is not running")

    monkeypatch.setattr(cli, "request_explanation", boom)
    assert cli.main(["--input", str(path), "--explain"]) == 0
    captured = capsys.readouterr()
    assert "## AI explanation" not in captured.out
    assert "explanation skipped" in captured.err
    assert "Ollama is not running" in captured.err


def test_parse_specs():
    part = cli.parse_part_spec("Bench seat:48x12x0.75:2:length:walnut")
    assert part.name == "Bench seat"
    assert part.quantity == 2
    assert part.grain == "length"
    assert part.material == "walnut"

    board = cli.parse_board_spec("Pine:96x24x0.75:unlimited:50:width")
    assert board.quantity is None
    assert board.price == 50.0
    assert board.grain == "width"


def test_cli_accepts_cost_objective(tmp_path, capsys):
    path = write_project(tmp_path)
    assert (
        cli.main(
            [
                "--input",
                str(path),
                "--format",
                "json",
                "--objective",
                "cost",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert data["objective"] == "cost"
    assert data["summary"]["objective"] == "cost"
