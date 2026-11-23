import subprocess
import sys
from tools.common import log_event, save_result


def run():
    result = subprocess.run(
        [sys.executable, "scripts/ci_build.py", "--check-only"],
        capture_output=True, text=True
    )
    report = {
        "agent": "Automated Testing",
        "status": "passed" if result.returncode == 0 else "failed",
        "exit_code": result.returncode,
        "output": result.stdout + result.stderr,
        "test_results": "outputs/test-results.xml",
    }
    save_result("testing-agent.json", report)
    log_event("testing", "pipeline_quality_gate", report)
    return report
