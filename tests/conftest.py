"""
pytest setup for running both inside and outside QGIS.

pytest-qgis starts a QgsApplication and provides a mocked QgisInterface. The
tests expect the plugin to be loaded in ``qgis.utils.plugins``, as QGIS does
when it starts. Inside QGIS, use its existing interface and plugin instead.
"""

from pathlib import Path

import pytest
import qgis.utils
from qgis.core import QgsMeshLayer, QgsProject
from qgis.gui import QgsLayerTreeMapCanvasBridge, QgsMapCanvas

import imodqgis

RUNNING_IN_QGIS = qgis.utils.iface is not None


if RUNNING_IN_QGIS:
    @pytest.fixture(scope="session")
    def qgis_iface():
        return qgis.utils.iface


@pytest.fixture(autouse=True, scope="session")
def imodqgis_plugin(qgis_iface):
    if RUNNING_IN_QGIS:
        yield qgis.utils.plugins["imodqgis"]
        return


    # The mocked addDockWidget does nothing, so docks would never become
    # visible. Add them to the (shown) main window like QGIS does.
    main_window = qgis_iface.mainWindow()
    qgis_iface.addDockWidget = main_window.addDockWidget
    qgis_iface.removeDockWidget = main_window.removeDockWidget
    main_window.show()

    plugin = imodqgis.classFactory(qgis_iface)
    plugin.initGui()
    qgis.utils.plugins["imodqgis"] = plugin
    yield plugin
    main_window.close()
    del qgis.utils.plugins["imodqgis"]


@pytest.fixture(scope="session")
def plugin_modules(imodqgis_plugin):
    imodqgis_plugin._import_all_submodules()
    return imodqgis_plugin


@pytest.fixture(scope="session")
def testdata_dir():
    return Path(__file__).parent / "testdata"


@pytest.fixture(scope="session")
def ipf_borehole_path(testdata_dir):
    return (testdata_dir / "ipf-borehole" / "boreholes.ipf").resolve()


@pytest.fixture(scope="session")
def ipf_timeseries_path(testdata_dir):
    return (testdata_dir / "ipf-timeseries" / "timeseries.ipf").resolve()


@pytest.fixture
def map_canvas():
    canvas = QgsMapCanvas()
    try:
        yield canvas
    finally:
        tool = canvas.mapTool()
        if tool is not None:
            canvas.unsetMapTool(tool)
        canvas.close()


@pytest.fixture
def bridged_canvas(map_canvas):
    project = QgsProject.instance()
    original_layers = set(project.mapLayers())
    bridge = QgsLayerTreeMapCanvasBridge(project.layerTreeRoot(), map_canvas)
    try:
        yield map_canvas, bridge
    finally:
        for layer_id in set(project.mapLayers()) - original_layers:
            project.removeMapLayer(layer_id)


@pytest.fixture
def mesh_layer(testdata_dir):
    project = QgsProject.instance()
    layer = QgsMeshLayer(str(testdata_dir / "tri-time-test.nc"), "tri-time-test.nc", "mdal")
    assert layer.isValid()
    project.addMapLayer(layer)
    try:
        yield layer
    finally:
        project.removeMapLayer(layer.id())


@pytest.fixture
def timeseries_widget(imodqgis_plugin):
    imodqgis_plugin.toggle_timeseries()
    dock = imodqgis_plugin.timeseries_widget
    try:
        yield dock.widget()
    finally:
        dock.close()
