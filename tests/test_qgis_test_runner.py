from __future__ import annotations

import runpy
import subprocess
from pathlib import Path
from typing import Callable

import pytest


@pytest.mark.parametrize("pytest_status", [0, 1, 2, 3, 4, 5])
def test_runner_returns_pytest_status(
    monkeypatch: pytest.MonkeyPatch, pytest_status: int
) -> None:
    from scripts import qgis_test_runner

    def run_qgis(
        command: list[str], env: dict[str, str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        assert command[:3] == ["xvfb-run", "-a", "qgis"]
        result = qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"])
        assert not result.exists()
        result.write_text(str(pytest_status), encoding="ascii")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() == pytest_status


@pytest.mark.parametrize("result", [None, "", "garbage", "6", "0\n1", "-1"])
def test_runner_rejects_missing_or_invalid_result(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    result: str | None,
) -> None:
    from scripts import qgis_test_runner

    def run_qgis(
        command: list[str], env: dict[str, str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        if result is not None:
            qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"]).write_text(result)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "result" in capsys.readouterr().err.lower()


def test_runner_rejects_qgis_crash_even_after_success(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts import qgis_test_runner

    def run_qgis(
        command: list[str], env: dict[str, str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"]).write_text("0")
        return subprocess.CompletedProcess(command, -11)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "qgis" in capsys.readouterr().err.lower()


def test_runner_reports_qgis_startup_timeout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from scripts import qgis_test_runner

    def run_qgis(
        command: list[str], env: dict[str, str], timeout: float
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "timed out" in capsys.readouterr().err.lower()


def test_qgis_callback_publishes_pytest_result_and_exits(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from scripts import qgis_test_runner

    result = tmp_path / "result"
    monkeypatch.setenv("IMODQGIS_TEST_RESULT", str(result))
    monkeypatch.setattr(pytest, "main", lambda args: 5)
    exited: list[bool] = []

    qgis_test_runner.run_pytest(lambda: exited.append(True))

    assert result.read_text() == "5"
    assert exited == [True]
    assert "pytest finished with exit status 5" in capsys.readouterr().out


def test_qgis_callback_exits_without_result_if_pytest_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from scripts import qgis_test_runner

    result = tmp_path / "result"
    monkeypatch.setenv("IMODQGIS_TEST_RESULT", str(result))

    def failing_pytest(args: list[str]) -> int:
        raise RuntimeError("pytest crashed")

    monkeypatch.setattr(pytest, "main", failing_pytest)
    exited: list[bool] = []
    with pytest.raises(RuntimeError, match="pytest crashed"):
        qgis_test_runner.run_pytest(lambda: exited.append(True))
    assert not result.exists()
    assert exited == [True]


def test_qgis_startup_defers_tests_until_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import qgis.PyQt.QtCore
    import qgis.utils

    from scripts import qgis_test_runner

    callbacks: list[Callable[[], None]] = []
    scheduled: list[tuple[int, Callable[[], None]]] = []
    executed: list[Callable[[], None]] = []

    class Signal:
        def connect(self, callback: Callable[[], None]) -> None:
            callbacks.append(callback)

    class Interface:
        initializationCompleted = Signal()

    class Timer:
        @staticmethod
        def singleShot(delay: int, callback: Callable[[], None]) -> None:
            scheduled.append((delay, callback))

    monkeypatch.setattr(qgis.utils, "iface", Interface())
    monkeypatch.setattr(qgis.PyQt.QtCore, "QTimer", Timer)
    monkeypatch.setattr(
        qgis_test_runner,
        "run_pytest",
        lambda quit_qgis: executed.append(quit_qgis),
    )

    runpy.run_path(str(qgis_test_runner.ROOT / "scripts" / "qgis_test_startup.py"))
    assert len(callbacks) == 1
    callbacks[0]()
    assert not executed
    assert len(scheduled) == 1
    assert scheduled[0][0] == 0
    scheduled[0][1]()
    assert len(executed) == 1


@pytest.mark.parametrize("initial_count", [0, 1])
def test_shutdown_waits_for_active_tasks_before_quitting(initial_count: int) -> None:
    from scripts import qgis_test_runner

    class Signal:
        callback: Callable[[], None]

        def connect(self, callback: Callable[[], None]) -> None:
            self.callback = callback

    class Manager:
        allTasksFinished = Signal()

        def __init__(self) -> None:
            self.count = initial_count
            self.cancelled = False

        def countActiveTasks(self, include_hidden: bool) -> int:
            assert include_hidden
            return self.count

        def cancelAll(self) -> None:
            self.cancelled = True

    manager = Manager()
    scheduled: list[Callable[[], None]] = []
    quit_calls: list[bool] = []
    project_changes: list[bool] = []

    class Project:
        def setDirty(self, dirty: bool) -> None:
            project_changes.append(dirty)

    qgis_test_runner.shutdown_qgis(
        manager, Project(), scheduled.append, lambda: quit_calls.append(True)
    )
    assert manager.cancelled
    if initial_count:
        assert not scheduled
        manager.count = 0
        manager.allTasksFinished.callback()
    assert len(scheduled) == 1
    scheduled[0]()
    assert project_changes == [False]
    assert quit_calls == [True]
