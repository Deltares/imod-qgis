"""QGIS --code entry point; run tests once the interface is ready."""

from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtCore import QCoreApplication, QTimer
from qgis.utils import iface

from scripts.qgis_test_runner import run_pytest, shutdown_qgis


def quit_qgis():
    shutdown_qgis(
        QgsApplication.taskManager(),
        QgsProject.instance(),
        lambda callback: QTimer.singleShot(0, callback),
        QCoreApplication.quit,
    )


iface.initializationCompleted.connect(
    lambda: QTimer.singleShot(0, lambda: run_pytest(quit_qgis))
)
