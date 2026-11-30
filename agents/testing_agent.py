import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from tools.common import ask_llm, log_event, save_result

ROOT = Path(__file__).resolve().parents[1]
TEST_RESULTS = ROOT / "outputs" / "test-results.xml"

ANALYSIS_SYSTEM = """
You are an automated test-result interpreter.
Use only the supplied pytest exit code and aggregate JUnit counts.
Do not claim to have inspected source code or individual test output.
Return a concise summary and a practical next step.
This analysis is advisory and must not change the deterministic test result.
"""


def _read_test_counts():
    try:
        root = ET.parse(TEST_RESULTS).getroot()
    except (OSError, ET.ParseError):
        return None

    return {
        name: int(root.attrib.get(name, 0))
        for name in ("tests", "failures", "errors", "skipped")
    }


def _interpret_result(exit_code, test_counts):
    if not os.getenv("OPENAI_MODEL") or not os.getenv("OPENAI_API_KEY"):
        result = {
            "status": "skipped",
            "reason": "OPENAI_MODEL and OPENAI_API_KEY are required for analysis.",
        }
        log_event("testing", "ai_interpretation_skipped", result)
        return result

    try:
        from openai import OpenAIError
    except ImportError:
        result = {
            "status": "unavailable",
            "reason": "The OpenAI SDK is not installed.",
        }
        log_event("testing", "ai_interpretation_unavailable", result)
        return result

    try:
        analysis = ask_llm(
            "testing",
            ANALYSIS_SYSTEM,
            {
                "test_status": "passed" if exit_code == 0 else "failed",
                "exit_code": exit_code,
                "junit_counts": test_counts,
            },
            ["summary", "recommendation"],
        )
    except (RuntimeError, OpenAIError) as error:
        result = {
            "status": "unavailable",
            "reason": f"OpenAI analysis failed ({type(error).__name__}).",
        }
        log_event("testing", "ai_interpretation_unavailable", result)
        return result

    if not isinstance(analysis.get("summary"), str) or not isinstance(
        analysis.get("recommendation"), str
    ):
        result = {
            "status": "unavailable",
            "reason": "OpenAI returned an invalid analysis shape.",
        }
        log_event("testing", "ai_interpretation_invalid", result)
        return result

    result = {"status": "completed", **analysis}
    log_event("testing", "ai_test_interpretation", result)
    return result


def run():
    result = subprocess.run(
        [sys.executable, "scripts/ci_build.py", "--check-only"],
        capture_output=True, text=True
    )
    exit_code = result.returncode
    test_counts = _read_test_counts()
    report = {
        "agent": "Automated Testing",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "output": result.stdout + result.stderr,
        "test_results": str(TEST_RESULTS.relative_to(ROOT)),
        "test_counts": test_counts,
    }
    report["ai_analysis"] = _interpret_result(exit_code, test_counts)
    save_result("testing-agent.json", report)
    log_event("testing", "pipeline_quality_gate", report)
    return report
