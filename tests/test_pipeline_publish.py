import subprocess

from agents import pipeline_agent


def _success(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


def _configure_publish(monkeypatch, git_responses, changed_paths=None):
    calls = []
    monkeypatch.setenv("EXPECTED_REPOSITORY", "example-owner/personal-site")
    monkeypatch.setenv("GIT_REMOTE", "origin")
    monkeypatch.setenv("GIT_BRANCH", "main")
    default_responses = {
        ("branch", "--show-current"): _success(stdout="main\n"),
        ("remote", "get-url", "origin"): _success(
            stdout="https://github.com/example-owner/personal-site.git\n"
        ),
        ("diff", "--cached", "--name-only", "-z"): _success(
            stdout="website/index.html\0"
        ),
        ("rev-parse", "HEAD"): _success(stdout="abc123\n"),
    }

    def fake_git(*arguments):
        calls.append(arguments)
        return git_responses.get(arguments, default_responses.get(arguments, _success()))

    monkeypatch.setattr(pipeline_agent, "_git", fake_git)
    monkeypatch.setattr(
        pipeline_agent,
        "run",
        lambda: {"status": "passed", "missing": []},
    )
    monkeypatch.setattr(
        pipeline_agent.testing_agent,
        "run",
        lambda: {"status": "passed", "exit_code": 0},
    )
    monkeypatch.setattr(
        pipeline_agent,
        "_changed_paths",
        lambda: changed_paths or ["website/index.html"],
    )
    monkeypatch.setattr(pipeline_agent, "save_result", lambda *args: None)
    monkeypatch.setattr(pipeline_agent, "log_event", lambda *args: None)
    return calls


def test_publish_runs_tests_then_approves_commits_and_pushes(monkeypatch):
    git_responses = {
        ("branch", "--show-current"): _success(stdout="main\n"),
        ("remote", "get-url", "origin"): _success(
            stdout="https://github.com/example-owner/personal-site.git\n"
        ),
        ("diff", "--cached", "--name-only", "-z"): _success(
            stdout="website/index.html\0"
        ),
        ("rev-parse", "HEAD"): _success(stdout="abc123\n"),
    }
    calls = _configure_publish(monkeypatch, git_responses)
    sequence = []
    monkeypatch.setattr(
        pipeline_agent.testing_agent,
        "run",
        lambda: sequence.append("tests") or {"status": "passed", "exit_code": 0},
    )
    monkeypatch.setattr(
        pipeline_agent,
        "approve",
        lambda message: sequence.append("approval") or True,
    )

    result = pipeline_agent.publish("Publish website update")

    assert result["status"] == "pushed"
    assert result["commit"] == "abc123"
    assert result["pipeline_triggered"] is True
    assert sequence == ["tests", "approval"]
    assert calls[-3:] == [
        ("commit", "-m", "Publish website update"),
        ("rev-parse", "HEAD"),
        ("push", "origin", "main"),
    ]


def test_publish_blocks_commit_and_push_when_tests_fail(monkeypatch):
    calls = _configure_publish(monkeypatch, {})
    monkeypatch.setattr(
        pipeline_agent.testing_agent,
        "run",
        lambda: {"status": "failed", "exit_code": 1},
    )
    monkeypatch.setattr(
        pipeline_agent, "approve", lambda message: (_ for _ in ()).throw(
            AssertionError("Approval must not be requested when tests fail")
        )
    )

    result = pipeline_agent.publish("Should not publish")

    assert result["status"] == "blocked"
    assert "tests failed" in result["reason"]
    assert not any(call[0] in {"add", "commit", "push"} for call in calls)


def test_publish_blocks_unexpected_remote(monkeypatch):
    _configure_publish(
        monkeypatch,
        {
            ("branch", "--show-current"): _success(stdout="main\n"),
            ("remote", "get-url", "origin"): _success(
                stdout="https://github.com/someone-else/project.git\n"
            ),
        },
    )

    result = pipeline_agent.publish("Wrong remote")

    assert result["status"] == "blocked"
    assert "does not match EXPECTED_REPOSITORY" in result["reason"]


def test_publish_requires_expected_repository_configuration(monkeypatch):
    _configure_publish(monkeypatch, {})
    monkeypatch.delenv("EXPECTED_REPOSITORY")

    result = pipeline_agent.publish("Publish website update")

    assert result["status"] == "blocked"
    assert "does not match EXPECTED_REPOSITORY" in result["reason"]


def test_publish_blocks_protected_files(monkeypatch):
    _configure_publish(
        monkeypatch,
        {
            ("branch", "--show-current"): _success(stdout="main\n"),
            ("remote", "get-url", "origin"): _success(
                stdout="https://github.com/example-owner/personal-site.git\n"
            ),
        },
        changed_paths=[".env"],
    )

    result = pipeline_agent.publish("Never publish credentials")

    assert result["status"] == "blocked"
    assert result["protected_paths"] == [".env"]
