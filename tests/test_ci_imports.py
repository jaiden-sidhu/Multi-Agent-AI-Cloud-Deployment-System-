import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_agents_import_without_openai_configuration():
    environment = os.environ.copy()
    environment.pop("OPENAI_API_KEY", None)
    environment.pop("OPENAI_MODEL", None)
    environment["PYTHON_DOTENV_DISABLED"] = "1"
    script = """
import builtins
original_import = builtins.__import__
def import_without_openai(name, *args, **kwargs):
    if name == "openai" or name.startswith("openai."):
        raise AssertionError("Pipeline imports must not require the OpenAI SDK")
    return original_import(name, *args, **kwargs)
builtins.__import__ = import_without_openai
from agents import pipeline_agent, testing_agent
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
