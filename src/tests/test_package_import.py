# -*- coding: utf-8 -*-
"""Importing stockyard must have no visible side effects.

The CLI's stdout is a data channel for AI agents (ADR-0003), so nothing may be written to it merely by
importing the package.
"""
import subprocess
import sys


def _run(code: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)


def test_import_writes_nothing_to_stdout_or_stderr():
    result = _run("import stockyard")
    assert result.stdout == ""
    assert result.stderr == ""


def test_import_does_not_configure_root_logging():
    result = _run("import logging, stockyard; print(len(logging.getLogger().handlers))")
    assert result.stdout.strip() == "0"


def test_version_matches_the_package_version():
    """``stockyard.__version__`` is bumped with pyproject (``[tool.bumpversion]``), never left behind."""
    import tomllib  # pylint: disable=import-outside-toplevel
    from pathlib import Path  # pylint: disable=import-outside-toplevel

    import stockyard  # pylint: disable=import-outside-toplevel

    pyproject = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8"))
    assert stockyard.__version__ == pyproject["tool"]["poetry"]["version"]
    targets = [entry["filename"] for entry in pyproject["tool"]["bumpversion"]["files"]]
    assert "src/stockyard/__init__.py" in targets
