"""Tests for NanoCode's extensible AI integration architecture."""

import json

from nanocode import (
    AIContextBuilder,
    AIResponse,
    BaseRuntimeHook,
    NanoEngine,
    NullAIProvider,
    TracingHook,
)


class _StubProvider:
    """Test double implementing the AIProvider protocol."""

    @property
    def name(self) -> str:
        return "stub-provider"

    def complete(self, prompt: str, *, context=None) -> AIResponse:
        return AIResponse(available=True, provider=self.name, content=f"echo:{prompt}", metadata={"ctx": bool(context)})

    def explain_error(self, error, *, source: str = "") -> AIResponse:
        return AIResponse(available=True, provider=self.name, content=f"explain:{error.code}")

    def suggest_fix(self, error, *, source: str = "") -> AIResponse:
        return AIResponse(available=True, provider=self.name, content="fix", suggestions=[error.hint or "check code"])


def test_null_ai_provider_is_honest():
    provider = NullAIProvider()
    res = provider.complete("write fib")
    assert res.available is False
    assert provider.name == "none"


def test_custom_ai_provider_registration():
    engine = NanoEngine()
    engine.set_ai_provider(_StubProvider())
    assert engine.plugins.ai_provider.name == "stub-provider"
    ctx = engine.inspect("let x = 1\nprint x")
    resp = engine.plugins.ai_provider.complete("analyze", context=ctx.to_dict())
    assert resp.available is True
    assert resp.metadata["ctx"] is True


def test_tracing_hook_records_pipeline_events():
    hook = TracingHook()
    engine = NanoEngine()
    engine.register_hook(hook)
    engine.run("let x = 1\nlet y = x + 2")
    assert any("lexed" in e for e in hook.events)
    assert any("parsed" in e for e in hook.events)
    assert any("analyzed" in e for e in hook.events)
    assert any("exec LetStmt" in e for e in hook.events)


def test_context_builder_produces_valid_json():
    engine = NanoEngine()
    ctx = engine.inspect("fn add(a, b)\n  give a + b\nend\nprint add(1, 2)", filename="calc.nano")
    parsed = json.loads(ctx.to_json())
    assert parsed["filename"] == "calc.nano"
    assert parsed["ast"]["kind"] == "Program"
    assert len(parsed["tokens"]) > 0
    assert parsed["symbols"]["scope"] == "<global>"
    assert "NanoCode Syntax Summary" in parsed["language_spec"]


def test_context_builder_captures_parse_error():
    ctx = NanoEngine().inspect("let = 42", filename="bad.nano")
    assert len(ctx.diagnostics) == 1
    assert ctx.diagnostics[0]["severity"] == "error"


def test_language_overview_contains_required_keywords():
    info = AIContextBuilder.language_overview()
    for kw in ("let", "fn", "print", "ask", "give", "if", "else", "loop", "repeat", "end"):
        assert kw in info["keywords"]


def test_base_runtime_hook_subclassing():
    seen: list[str] = []

    class MyHook(BaseRuntimeHook):
        def on_after_parse(self, program, filename: str) -> None:
            seen.append(f"{filename}:{len(program.statements)}")

    engine = NanoEngine()
    engine.register_hook(MyHook())
    engine.run("let a = 1\nlet b = 2", filename="demo.nano")
    assert seen == ["demo.nano:2"]
