import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from agents import testing_agent
from tools.common import approve, log_event, save_result

ROOT = Path(__file__).resolve().parents[1]
PROTECTED_NAMES = {
    ".aws",
    ".env",
    "credentials.json",
    "secrets.json",
}
PROTECTED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


def _git(*arguments):
    return subprocess.run(
        ["git", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _changed_paths():
    result = _git("status", "--porcelain=v1", "--untracked-files=all", "-z")
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Unable to inspect Git status.")

    entries = result.stdout.split("\0")
    paths = []
    for entry in entries:
        if not entry:
            continue
        status = entry[:2]
        path = entry[3:]
        if "R" in status or "C" in status:
            raise RuntimeError("Rename/copy changes must be resolved manually before publishing.")
        paths.append(path)
    return paths


def _protected_paths(paths):
    protected = []
    for path in paths:
        candidate = Path(path)
        parts = {part.casefold() for part in candidate.parts}
        name = candidate.name.casefold()
        if (
            parts & PROTECTED_NAMES
            or (name.startswith(".env.") and name != ".env.example")
            or candidate.suffix.casefold() in PROTECTED_SUFFIXES
        ):
            protected.append(path)
    return protected


def _is_expected_remote(remote_url, expected_repository):
    if not expected_repository:
        return False
    normalized = remote_url.strip()
    if normalized.startswith("git@github.com:"):
        repository = normalized.split(":", 1)[1]
    else:
        repository = urlsplit(normalized).path.lstrip("/")
    if repository.endswith(".git"):
        repository = repository[:-4]
    return repository == expected_repository


def _record_publish_result(result):
    save_result("pipeline-publish.json", result)
    log_event("pipeline", "git_publish", result)
    return result


def run():
    required = [
        "buildspec.yml",
        "buildspec-test.yml",
        "requirements-ci.txt",
        "scripts/ci_build.py",
        "scripts/rollback.py",
    ]
    missing = [path for path in required if not (ROOT / path).is_file()]
    result = {
        "agent": "Pipeline Engineering",
        "status": "passed" if not missing else "failed",
        "missing": missing,
        "stages": ["source", "test", "approval", "deploy", "verify", "recovery"],
    }
    save_result("pipeline-agent.json", result)
    log_event("pipeline", "pipeline_validation", result)
    return result


def publish(commit_message, remote=None, branch=None):
    remote = remote or os.getenv("GIT_REMOTE", "origin")
    branch = branch or os.getenv("GIT_BRANCH", "main")
    expected_repository = os.getenv("EXPECTED_REPOSITORY", "").strip()

    if not commit_message or not commit_message.strip():
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "A non-empty commit message is required.",
        })

    validation = run()
    if validation["status"] != "passed":
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "Pipeline configuration validation failed.",
            "validation": validation,
        })

    current_branch = _git("branch", "--show-current")
    if current_branch.returncode or current_branch.stdout.strip() != branch:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "The current branch must match the configured push branch.",
            "current_branch": current_branch.stdout.strip(),
            "required_branch": branch,
            "error": current_branch.stderr.strip() or None,
        })

    remote_url = _git("remote", "get-url", remote)
    if (
        remote_url.returncode
        or not _is_expected_remote(remote_url.stdout, expected_repository)
    ):
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "The configured Git remote does not match EXPECTED_REPOSITORY.",
            "remote": remote,
            "remote_url": remote_url.stdout.strip(),
            "error": remote_url.stderr.strip() or None,
        })

    paths = _changed_paths()
    if not paths:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "no_changes",
            "reason": "There are no tracked or untracked project changes to publish.",
            "remote": remote,
            "branch": branch,
        })

    protected = _protected_paths(paths)
    if protected:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "Protected credential or key files cannot be included.",
            "protected_paths": protected,
        })

    print("The following changed files are candidates for the commit:")
    for path in paths:
        print(f"  {path}")

    test_report = testing_agent.run()
    if test_report["status"] != "passed":
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "Automated tests failed; no commit or push was performed.",
            "test_report": test_report,
        })

    confirmation = (
        f"Commit the listed files and push to {remote}/{branch}? "
        "This push may trigger the configured CI/CD pipeline."
    )
    if not approve(confirmation):
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "not_approved",
            "remote": remote,
            "branch": branch,
            "files": paths,
            "test_status": test_report["status"],
        })

    add_result = _git("add", "--", *paths)
    if add_result.returncode:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "failed",
            "stage": "git_add",
            "error": add_result.stderr.strip(),
        })

    staged_paths = _git("diff", "--cached", "--name-only", "-z")
    if staged_paths.returncode:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "failed",
            "stage": "inspect_staged_changes",
            "error": staged_paths.stderr.strip(),
        })
    staged_files = [path for path in staged_paths.stdout.split("\0") if path]
    staged_protected = _protected_paths(staged_files)
    if staged_protected:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "blocked",
            "reason": "Protected files were already staged and cannot be committed.",
            "protected_paths": staged_protected,
        })
    if not staged_files:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "no_changes",
            "reason": "No commit-able changes remain after staging.",
        })

    commit_result = _git("commit", "-m", commit_message.strip())
    if commit_result.returncode:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "failed",
            "stage": "git_commit",
            "error": commit_result.stderr.strip() or commit_result.stdout.strip(),
            "files": staged_files,
        })

    commit_hash = _git("rev-parse", "HEAD")
    if commit_hash.returncode:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "push_failed",
            "stage": "read_commit",
            "error": commit_hash.stderr.strip(),
            "commit_output": commit_result.stdout.strip(),
        })

    commit_id = commit_hash.stdout.strip()
    push_result = _git("push", remote, branch)
    if push_result.returncode:
        return _record_publish_result({
            "agent": "Pipeline Engineering",
            "status": "push_failed",
            "stage": "git_push",
            "commit": commit_id,
            "remote": remote,
            "branch": branch,
            "error": push_result.stderr.strip() or push_result.stdout.strip(),
            "message": "The local commit was created, but the push failed.",
        })

    return _record_publish_result({
        "agent": "Pipeline Engineering",
        "status": "pushed",
        "commit": commit_id,
        "remote": remote,
        "branch": branch,
        "files": staged_files,
        "test_status": test_report["status"],
        "push_output": push_result.stderr.strip() or push_result.stdout.strip(),
        "pipeline_triggered": True,
    })
