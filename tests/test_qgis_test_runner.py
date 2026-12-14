import runpy
import subprocess

import pytest


@pytest.mark.parametrize("pytest_status", [0, 1, 2, 3, 4, 5])
def test_runner_returns_pytest_status(monkeypatch, pytest_status):
    from scripts import qgis_test_runner

    def run_qgis(command, env, timeout):
        assert command[:3] == ["xvfb-run", "-a", "qgis"]
        result = qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"])
        assert not result.exists()
        result.write_text(str(pytest_status), encoding="ascii")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() == pytest_status


@pytest.mark.parametrize("result", [None, "", "garbage", "6", "0\n1", "-1"])
def test_runner_rejects_missing_or_invalid_result(monkeypatch, capsys, result):
    from scripts import qgis_test_runner

    def run_qgis(command, env, timeout):
        if result is not None:
            qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"]).write_text(result)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "result" in capsys.readouterr().err.lower()


def test_runner_rejects_qgis_crash_even_after_success(monkeypatch, capsys):
    from scripts import qgis_test_runner

    def run_qgis(command, env, timeout):
        qgis_test_runner.Path(env["IMODQGIS_TEST_RESULT"]).write_text("0")
        return subprocess.CompletedProcess(command, -11)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "qgis" in capsys.readouterr().err.lower()


def test_runner_reports_qgis_startup_timeout(monkeypatch, capsys):
    from scripts import qgis_test_runner

    def run_qgis(command, env, timeout):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(qgis_test_runner.subprocess, "run", run_qgis)
    assert qgis_test_runner.main() != 0
    assert "timed out" in capsys.readouterr().err.lower()


def test_qgis_callback_publishes_pytest_result_and_exits(monkeypatch, tmp_path, capsys):
    from scripts import qgis_test_runner

    result = tmp_path / "result"
    monkeypatch.setenv("IMODQGIS_TEST_RESULT", str(result))
    monkeypatch.setattr(pytest, "main", lambda args: 5)
    exited = []

    qgis_test_runner.run_pytest(lambda: exited.append(True))

    assert result.read_text() == "5"
    assert exited == [True]
    assert "pytest finished with exit status 5" in capsys.readouterr().out


def test_qgis_callback_exits_without_result_if_pytest_raises(monkeypatch, tmp_path):
    from scripts import qgis_test_runner

    result = tmp_path / "result"
    monkeypatch.setenv("IMODQGIS_TEST_RESULT", str(result))

    def failing_pytest(args):
        raise RuntimeError("pytest crashed")

    monkeypatch.setattr(pytest, "main", failing_pytest)
    exited = []
    with pytest.raises(RuntimeError, match="pytest crashed"):
        qgis_test_runner.run_pytest(lambda: exited.append(True))
    assert not result.exists()
    assert exited == [True]


def test_qgis_startup_defers_tests_until_event_loop(monkeypatch):
    import qgis.PyQt.QtCore
    import qgis.utils

    from scripts import qgis_test_runner

    callbacks = []
    scheduled = []
    executed = []

    class Signal:
        def connect(self, callback):
            callbacks.append(callback)

    class Interface:
        initializationCompleted = Signal()

    class Timer:
        @staticmethod
        def singleShot(delay, callback):
            scheduled.append((delay, callback))

    monkeypatch.setattr(qgis.utils, "iface", Interface())
    monkeypatch.setattr(qgis.PyQt.QtCore, "QTimer", Timer)
    monkeypatch.setattr(qgis_test_runner, "run_pytest", lambda quit_qgis: executed.append(quit_qgis))

    runpy.run_path(str(qgis_test_runner.ROOT / "scripts" / "qgis_test_startup.py"))
    assert len(callbacks) == 1
    callbacks[0]()
    assert not executed
    assert len(scheduled) == 1
    assert scheduled[0][0] == 0
    scheduled[0][1]()
    assert len(executed) == 1


@pytest.mark.parametrize("initial_count", [0, 1])
def test_shutdown_waits_for_active_tasks_before_quitting(initial_count):
    from scripts import qgis_test_runner

    class Signal:
        def connect(self, callback):
            self.callback = callback

    class Manager:
        allTasksFinished = Signal()

        def __init__(self):
            self.count = initial_count
            self.cancelled = False

        def countActiveTasks(self, include_hidden):
            assert include_hidden
            return self.count

        def cancelAll(self):
            self.cancelled = True

    manager = Manager()
    scheduled = []
    quit_calls = []
    project_changes = []

    class Project:
        def setDirty(self, dirty):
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
