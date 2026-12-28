"""Tests for the NanoCode CLI and interactive multi-line REPL."""

import json

from nanocode.cli import main as cli_main
from nanocode.repl import NanoREPL, needs_more_input


def test_cli_eval_and_version(capsys):
    assert cli_main(["version"]) == 0
    assert "nanocode" in capsys.readouterr().out

    assert cli_main(["eval", 'print "hi", 2 + 3']) == 0
    assert capsys.readouterr().out.strip() == "hi 5"

    assert cli_main(["-c", "print 10 * 4"]) == 0
    assert capsys.readouterr().out.strip() == "40"


def test_cli_run_check_tokens_ast_context(tmp_path, capsys):
    script = tmp_path / "sample.nano"
    script.write_text('let msg = "ok"\nprint msg\n', encoding="utf-8")

    # Shorthand execution: nanocode sample.nano
    assert cli_main([str(script)]) == 0
    assert capsys.readouterr().out.strip() == "ok"

    assert cli_main(["check", str(script), "--json"]) == 0
    check_data = json.loads(capsys.readouterr().out)
    assert check_data["ok"] is True

    assert cli_main(["tokens", str(script), "--json"]) == 0
    tok_data = json.loads(capsys.readouterr().out)
    assert tok_data[0]["type"] == "LET"

    assert cli_main(["ast", str(script), "--no-spans"]) == 0
    ast_data = json.loads(capsys.readouterr().out)
    assert ast_data["kind"] == "Program"

    assert cli_main(["context", str(script)]) == 0
    ctx_data = json.loads(capsys.readouterr().out)
    assert ctx_data["ast"]["kind"] == "Program"


def test_cli_args_passing_and_error_exit(tmp_path, capsys):
    script = tmp_path / "args.nano"
    script.write_text('print ARGS.join(",")\n', encoding="utf-8")
    assert cli_main(["run", str(script), "alpha", "beta"]) == 0
    assert capsys.readouterr().out.strip() == "alpha,beta"

    bad = tmp_path / "bad.nano"
    bad.write_text("print nope\n", encoding="utf-8")
    assert cli_main(["run", str(bad)]) == 1
    assert "E308" in capsys.readouterr().err


def test_repl_needs_more_input():
    assert needs_more_input("let x = 1") is False
    assert needs_more_input("fn f(x)\n  give x") is True
    assert needs_more_input("fn f(x)\n  give x\nend") is False
    assert needs_more_input("let a = [1, 2") is True
    assert needs_more_input("let a = [1, 2]") is False


def test_repl_session_multiline_and_commands():
    scripted_inputs = iter([
        "let x = 10",
        "let x = 20",  # interactive redeclare allowed
        "x + 5",
        "fn double(n)",
        "  give n * 2",
        "end",
        "double(x)",
        ":vars",
        ":ast 1 + 2",
        ":reset",
        ":vars",
        ":quit",
    ])
    outputs: list[str] = []
    repl = NanoREPL(
        input_fn=lambda prompt: next(scripted_inputs),
        output_fn=outputs.append,
        color=False,
        banner=False,
    )
    assert repl.run() == 0
    assert "25" in outputs
    assert "40" in outputs
    assert any("x = 20" in line for line in outputs)
    assert any('"BinaryExpr"' in line for line in outputs)
    assert "Session reset." in outputs
    assert "(no user-defined variables)" in outputs
