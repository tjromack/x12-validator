"""CLI shell: exit codes and output modes (tokenizer stage)."""

import json

from helpers import SIMPLE, interchange

from x12validator.cli import main


def write(tmp_path, text, name="f.x12"):
    p = tmp_path / name
    p.write_bytes(text.encode("latin-1"))
    return str(p)


def test_clean_exits_zero(tmp_path, capsys):
    assert main([write(tmp_path, interchange(*SIMPLE))]) == 0
    assert "no findings" in capsys.readouterr().out


def test_error_exits_one_and_json_carries_positions(tmp_path, capsys):
    path = write(tmp_path, interchange(*SIMPLE[:2]) + "SE*2")
    assert main(["--json", path]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["transactions"] == ["837:005010X222A1"]
    f = next(f for f in out["findings"] if f["code"] == "tok.unterminated_segment")
    assert (f["segment_index"], f["segment_id"], f["anchor"], f["transaction_control"]) == (
        4, "SE", "at", "0001")


def test_warning_exits_zero_unless_strict(tmp_path):
    path = write(tmp_path, "\xef\xbb\xbf" + interchange(*SIMPLE))
    assert main([path]) == 0
    assert main(["--strict", path]) == 1


def test_human_report_shows_reference_designator_and_line(tmp_path, capsys):
    path = write(tmp_path, interchange("NM1*85*2*A\x01B", sep="\n"))
    assert main([path]) == 1
    out = capsys.readouterr().out
    assert "seg 2 NM103 (line 2:" in out


def test_unreadable_file_exits_two(tmp_path, capsys):
    assert main([str(tmp_path / "missing.x12")]) == 2
