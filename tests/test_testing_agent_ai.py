import sys
import types

from agents import testing_agent


def _mock_test_run(monkeypatch, tmp_path, exit_code=0):
    results = tmp_path / "outputs" / "test-results.xml"
    results.parent.mkdir()
    results.write_text(
        '<testsuites tests="4" failures="1" errors="0" skipped="0"/>',
        encoding="utf-8",
    )
    monkeypatch.setattr(testing_agent, "TEST_RESULTS", results)
    monkeypatch.setattr(testing_agent, "ROOT", tmp_path)
    monkeypatch.setattr(
        testing_agent.subprocess,
        "run",
        lambda *args, **kwargs: types.SimpleNamespace(
            returncode=exit_code,
            stdout="pytest output that must not be sent to the model",
            stderr="",
        ),
    )


def test_testing_agent_adds_advisory_llm_summary_without_changing_test_status(
    monkeypatch, tmp_path
):
    _mock_test_run(monkeypatch, tmp_path, exit_code=1)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    fake_openai = types.ModuleType("openai")
    fake_openai.OpenAIError = type("OpenAIError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    calls = []
    events = []
    monkeypatch.setattr(
        testing_agent,
        "ask_llm",
        lambda agent, system, payload, required: (
            calls.append((agent, payload, required))
            or {
                "summary": "One test failed.",
                "recommendation": "Review the failing test before release.",
            }
        ),
    )
    monkeypatch.setattr(testing_agent, "save_result", lambda *args: None)
    monkeypatch.setattr(
        testing_agent, "log_event", lambda *args: events.append(args)
    )

    report = testing_agent.run()

    assert report["status"] == "failed"
    assert report["ai_analysis"]["status"] == "completed"
    assert report["test_counts"] == {
        "tests": 4,
        "failures": 1,
        "errors": 0,
        "skipped": 0,
    }
    assert calls[0][0] == "testing"
    assert calls[0][1] == {
        "test_status": "failed",
        "exit_code": 1,
        "junit_counts": report["test_counts"],
    }
    assert "output" not in calls[0][1]
    assert events[0][1] == "ai_test_interpretation"


def test_model_unavailable_does_not_change_successful_gate(
    monkeypatch, tmp_path
):
    _mock_test_run(monkeypatch, tmp_path)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(testing_agent, "save_result", lambda *args: None)
    events = []
    monkeypatch.setattr(
        testing_agent, "log_event", lambda *args: events.append(args)
    )

    report = testing_agent.run()

    assert report["status"] == "passed"
    assert report["ai_analysis"]["status"] == "skipped"
    assert events[0][1] == "ai_interpretation_skipped"


def test_model_request_error_does_not_change_failed_gate(
    monkeypatch, tmp_path
):
    _mock_test_run(monkeypatch, tmp_path, exit_code=1)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    fake_openai = types.ModuleType("openai")
    fake_openai.OpenAIError = type("OpenAIError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    monkeypatch.setattr(
        testing_agent,
        "ask_llm",
        lambda *args: (_ for _ in ()).throw(RuntimeError("model unavailable")),
    )
    monkeypatch.setattr(testing_agent, "save_result", lambda *args: None)
    events = []
    monkeypatch.setattr(
        testing_agent, "log_event", lambda *args: events.append(args)
    )

    report = testing_agent.run()

    assert report["status"] == "failed"
    assert report["ai_analysis"]["status"] == "unavailable"
    assert events[0][1] == "ai_interpretation_unavailable"
