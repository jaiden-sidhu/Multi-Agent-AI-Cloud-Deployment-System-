from pathlib import Path
from tools.common import log_event, save_result


def run():
    required = [
        "buildspec.yml",
        "buildspec-test.yml",
        "requirements-ci.txt",
        "scripts/ci_build.py",
        "scripts/rollback.py",
    ]
    missing = [path for path in required if not (Path(path).is_file())]
    result = {
        "agent": "Pipeline Engineering",
        "status": "passed" if not missing else "failed",
        "missing": missing,
        "stages": ["source", "test", "approval", "deploy", "verify", "recovery"],
    }
    save_result("pipeline-agent.json", result)
    log_event("pipeline", "pipeline_validation", result)
    return result
