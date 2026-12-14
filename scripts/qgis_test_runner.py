"""Launch pytest in a real QGIS process and propagate its exit status."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULT_ENV = "IMODQGIS_TEST_RESULT"
TIMEOUT_SECONDS = 1800


def shutdown_qgis(task_manager, project, schedule, quit_qgis):
    scheduled = False

    def exit_application():
        project.setDirty(False)
        quit_qgis()

    def finish():
        nonlocal scheduled
        if not scheduled and task_manager.countActiveTasks(True) == 0:
            scheduled = True
            schedule(exit_application)

    task_manager.allTasksFinished.connect(finish)
    task_manager.cancelAll()
    finish()


def run_pytest(quit_qgis):
    import pytest

    try:
        result = pytest.main([str(ROOT / "tests")])
        result_path = Path(os.environ[RESULT_ENV])
        temporary_path = result_path.with_suffix(".tmp")
        temporary_path.write_text(str(int(result)), encoding="ascii")
        temporary_path.replace(result_path)
        print(f"pytest finished with exit status {int(result)}; shutting down QGIS", flush=True)
        sys.stderr.flush()
    finally:
        quit_qgis()


def main():
    with tempfile.TemporaryDirectory(prefix="imodqgis-tests-") as directory:
        result_path = Path(directory) / "result"
        env = os.environ.copy()
        env[RESULT_ENV] = str(result_path)
        command = [
            "xvfb-run",
            "-a",
            "qgis",
            "--version-migration",
            "--nologo",
            "--code",
            str(ROOT / "scripts" / "qgis_test_startup.py"),
        ]
        try:
            process = subprocess.run(command, env=env, timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            print("QGIS test run timed out", file=sys.stderr)
            return 1
        if process.returncode:
            print(f"QGIS exited with status {process.returncode}", file=sys.stderr)
            return 1
        try:
            result = result_path.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            print("QGIS exited without a pytest result", file=sys.stderr)
            return 1
        except UnicodeDecodeError:
            print("QGIS produced an invalid pytest result", file=sys.stderr)
            return 1
        if result not in {"0", "1", "2", "3", "4", "5"}:
            print(f"QGIS produced an invalid pytest result: {result!r}", file=sys.stderr)
            return 1
        return int(result)


if __name__ == "__main__":
    sys.exit(main())
