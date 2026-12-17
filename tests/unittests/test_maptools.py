from __future__ import annotations

from typing import Iterator

import pytest
from qgis.core import (
    QgsGeometry,
    QgsLineString,
    QgsMultiLineString,
    QgsPoint,
    QgsPointXY,
)
from qgis.gui import (
    QgsMapCanvas,
    QgsRubberBand,
    QgsVertexMarker,
)
from qgis.PyQt.QtCore import QPoint, Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtTest import QSignalSpy, QTest

from imodqgis.widgets.maptools import (
    LineGeometryPickerWidget,
    MultipleLineGeometryPickerWidget,
    PickGeometryTool,
    PickPointGeometryTool,
    PointGeometryPickerWidget,
)


def assert_geometries_equal(actual: QgsGeometry, expected: QgsGeometry) -> None:
    assert actual.isNull() == expected.isNull()
    if not actual.isNull():
        assert actual.constGet().asWkt(14) == expected.constGet().asWkt(14)


class TestPickGeometryTool:
    @pytest.fixture(autouse=True)
    def setup_tool(self, map_canvas: QgsMapCanvas) -> None:
        self.canvas = map_canvas
        self.tool = PickGeometryTool(self.canvas)

    def test_canvasPressEvent(self) -> None:
        viewport = self.canvas.viewport()

        signalspy = QSignalSpy(self.tool.picked)
        self.canvas.setMapTool(self.tool)

        # Source of this solution:
        # https://gis.stackexchange.com/questions/250234/qtest-interactions-with-the-qgis-map-canvas
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
        capturing_first_click = self.tool.capturing
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(300, 300), delay=200)
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, pos=QPoint(400, 400), delay=400)
        capturing_last_click = self.tool.capturing

        assert capturing_first_click
        assert not capturing_last_click

        signals = list(signalspy)

        # Three signals are emitted (2 left clicks + 1 right click)
        assert len(signals) == 3

        points_clicked = [s[0][-1] for s in signals]
        # On first two clicks, click locations emitted
        assert points_clicked[0] == QgsPointXY(200, -199)
        assert points_clicked[1] == QgsPointXY(300, -299)
        # On right click, click location not emitted
        assert points_clicked[2] == QgsPointXY(300, -299)

        endpoint_is_end = [s[-1] for s in signals]

        assert endpoint_is_end == [False, False, True]


class TestLineGeometryPickerWidget:
    @pytest.fixture(autouse=True)
    def setup_widget(
        self, map_canvas: QgsMapCanvas
    ) -> Iterator[None]:
        self.canvas = map_canvas
        self.widget = LineGeometryPickerWidget(self.canvas)
        self.tooltype = PickGeometryTool
        self.signalspy = QSignalSpy(self.widget.geometries_changed)

        self.points = [QgsPointXY(200, -199), QgsPointXY(300, -299)]
        self.expected_geometry = QgsGeometry.fromPolylineXY(self.points)

        yield
        # Make sure MapTool is unset, otherwise QGIS dies during tests: "QGIS
        # died on signal 11"
        self.widget.stop_picking()

    def test_start_picking_map(self) -> None:
        # Test if properly initialized
        assert self.widget.pick_mode == 0

        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1  # == self.widget.PICK_MAP
        # Test if mapTool set
        assert type(self.canvas.mapTool()) == self.tooltype

    def test_stop_picking(self) -> None:
        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

    def test_start_and_stop_picking(self) -> None:
        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

    def test_picker_clicked(self) -> None:
        self.widget.picker_clicked()

        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

    def test_picker_clicked_was_active(self) -> None:
        self.widget.start_picking_map()
        self.widget.picker_clicked()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

    def test_on_picked_one_point(self) -> None:
        point = [QgsPointXY(200, -199)]

        assert len(self.signalspy) == 0

        self.widget.on_picked(point, False)

        assert self.widget.geometries == []
        assert len(self.signalspy) == 1

    def test_on_picked_two_points(self) -> None:
        assert len(self.signalspy) == 0  # No signals emitted

        self.widget.on_picked(self.points, False)

        assert_geometries_equal(self.widget.geometries[0], self.expected_geometry)
        assert len(self.signalspy) == 1  # Signal now emitted

    def test_on_picked_finished(self) -> None:
        assert len(self.signalspy) == 0

        self.widget.on_picked(self.points, True)

        assert_geometries_equal(self.widget.geometries[0], self.expected_geometry)
        assert len(self.signalspy) == 1
        assert self.widget.pick_mode == 0  # Picking should be stopped

    def test_clear_geometries(self) -> None:
        assert len(self.signalspy) == 0

        self.widget.on_picked(self.points, False)
        self.widget.clear_geometries()

        assert self.widget.geometries == []
        assert len(self.signalspy) == 2


class TestMultipleLineGeometryPickerWidget:
    @pytest.fixture(autouse=True)
    def setup_widget(
        self, map_canvas: QgsMapCanvas
    ) -> Iterator[None]:
        self.canvas = map_canvas
        self.widget = MultipleLineGeometryPickerWidget(self.canvas)
        self.tooltype = PickGeometryTool

        self.points = [QgsPointXY(200, -199), QgsPointXY(300, -299)]
        self.expected_geometry = QgsGeometry.fromPolylineXY(self.points)

        self.points2 = [QgsPointXY(300, -199), QgsPointXY(200, -299)]
        self.expected_geometry2 = QgsGeometry.fromPolylineXY(self.points2)

        yield
        # Make sure MapTool is unset, otherwise QGIS dies during tests: "QGIS
        # died on signal 11"
        self.widget.stop_picking()

    def test_start_picking_map(self) -> None:
        # Test if properly initialized
        assert self.widget.pick_mode == 0

        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1  # == self.widget.PICK_MAP
        # Test if mapTool set
        assert type(self.canvas.mapTool()) == self.tooltype

    def test_stop_picking(self) -> None:
        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

    def test_start_and_stop_picking(self) -> None:
        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

    def test_on_picked_one_point(self) -> None:
        point = [QgsPointXY(200, -199)]

        self.widget.on_picked(point, False)

        assert self.widget.geometries == []
        assert self.widget.last_geometry == None

        assert self.widget.rubber_bands == None
        assert self.widget.last_rubber_band == None

    def test_on_picked_not_finished(self) -> None:
        self.widget.on_picked(self.points, False)

        assert self.widget.geometries == []
        assert_geometries_equal(self.widget.last_geometry, self.expected_geometry)

        assert self.widget.rubber_bands == None
        assert type(self.widget.last_rubber_band) == QgsRubberBand

    def test_on_picked_finished(self) -> None:
        self.widget.on_picked(self.points, True)
        self.widget.on_picked(self.points2, True)

        assert len(self.widget.geometries) == 2
        assert_geometries_equal(self.widget.geometries[0], self.expected_geometry)
        assert_geometries_equal(self.widget.geometries[1], self.expected_geometry2)
        assert self.widget.last_geometry == None

        assert type(self.widget.rubber_bands) == QgsRubberBand
        assert self.widget.last_rubber_band == None

    def test_change_last_geometry(self) -> None:
        self.widget.last_geometry = self.expected_geometry
        self.widget.change_last_geometry()

        assert type(self.widget.last_rubber_band) == QgsRubberBand
        assert_geometries_equal(self.widget.last_rubber_band.asGeometry(), self.expected_geometry)
        assert self.widget.last_rubber_band.width() == 2
        assert self.widget.last_rubber_band.fillColor() == QColor(Qt.GlobalColor.red)

    def test_draw_geometry_list(self) -> None:
        self.widget.geometries = [self.expected_geometry, self.expected_geometry2]
        self.widget.draw_geometry_list()

        mls = QgsMultiLineString()
        for linestring in self.widget.geometries:
            linestring = [QgsPoint(x=p.x(), y=p.y()) for p in linestring.asPolyline()]
            linestring = QgsLineString(linestring)
            mls.addGeometry(linestring)

        expected_geometry = QgsGeometry(mls)

        assert type(self.widget.rubber_bands) == QgsRubberBand
        assert_geometries_equal(self.widget.rubber_bands.asGeometry(), expected_geometry)
        assert self.widget.rubber_bands.width() == 2
        assert self.widget.rubber_bands.fillColor() == QColor(Qt.GlobalColor.red)

    def test_clear_multilines(self) -> None:
        self.widget.geometries = [self.expected_geometry, self.expected_geometry2]
        self.widget.draw_geometry_list()
        self.widget.clear_multi_lines()

        assert self.widget.rubber_bands == None
        assert self.widget.geometries == []

    def test_clear_last_line(self) -> None:
        self.widget.last_geometry = self.expected_geometry
        self.widget.change_last_geometry()
        self.widget.clear_last_line()

        assert self.widget.last_rubber_band == None
        assert self.widget.last_geometry == None

    def test_clear_rubber_bands(self) -> None:
        self.widget.geometries = [self.expected_geometry, self.expected_geometry2]
        self.widget.draw_geometry_list()
        self.widget.last_geometry = self.expected_geometry
        self.widget.change_last_geometry()
        self.widget.clear_rubber_bands()

        assert self.widget.rubber_bands == None
        assert self.widget.geometries == []
        assert self.widget.last_rubber_band == None
        assert self.widget.last_geometry == None


class TestPickPointGeometryTool:
    @pytest.fixture(autouse=True)
    def setup_tool(self, map_canvas: QgsMapCanvas) -> None:
        self.canvas = map_canvas
        self.tool = PickPointGeometryTool(self.canvas)
        self.signalspy = QSignalSpy(self.tool.picked)

        self.canvas.setMapTool(self.tool)

    def test_canvasPressEvent(self) -> None:
        viewport = self.canvas.viewport()

        # Source of this solution:
        # https://gis.stackexchange.com/questions/250234/qtest-interactions-with-the-qgis-map-canvas
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(300, 300), delay=200)
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, pos=QPoint(400, 400), delay=400)

        signals = list(self.signalspy)

        # Three signals are emitted (2 left clicks + 1 right click)
        assert len(signals) == 3
        # Length of geometry list emitted should be 1
        is_length_1 = [len(s[0]) == 1 for s in signals]
        assert all(is_length_1)

        # On first two clicks, click locations emitted
        points_clicked = [s[0][0] for s in signals]
        assert points_clicked[0] == QgsPointXY(200, -199)
        assert points_clicked[1] == QgsPointXY(300, -299)
        assert points_clicked[2] == QgsPointXY(400, -399)

        endpoint_is_end = [s[-1] for s in signals]

        assert endpoint_is_end == [False, False, True]

    def test_canvasPressEvent_modified(self) -> None:
        """Add CTRL modifier"""
        viewport = self.canvas.viewport()

        # Source of this solution:
        # https://gis.stackexchange.com/questions/250234/qtest-interactions-with-the-qgis-map-canvas
        QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.LeftButton,
            modifier=Qt.KeyboardModifier.ControlModifier,
            pos=QPoint(300, 300),
            delay=200,
        )
        QTest.mouseClick(
            viewport,
            Qt.MouseButton.RightButton,
            modifier=Qt.KeyboardModifier.ControlModifier,
            pos=QPoint(400, 400),
            delay=400,
        )

        signals = list(self.signalspy)

        # Three signals are emitted (2 left clicks + 1 right click)
        assert len(signals) == 3
        # Length of geometry list emitted should be 1
        is_length_1 = [len(s[0]) == 1 for s in signals]
        assert all(is_length_1)

        # On first two clicks, click locations emitted
        points_clicked = [s[0][0] for s in signals]
        assert points_clicked[0] == QgsPointXY(200, -199)
        assert points_clicked[1] == QgsPointXY(300, -299)
        assert points_clicked[2] == QgsPointXY(400, -399)

        endpoint_is_end = [s[-1] for s in signals]
        assert endpoint_is_end == [False, False, True]

        is_ctrl_clicked = [s[2] for s in signals]
        # Last element should be False, because CTRL modifier is ignored upon
        # right-click.
        assert is_ctrl_clicked == [False, True, False]


class TestPointGeometryPickerWidget:
    @pytest.fixture(autouse=True)
    def setup_widget(self, map_canvas: QgsMapCanvas) -> None:
        self.canvas = map_canvas

        self.widget = PointGeometryPickerWidget(self.canvas)
        self.tooltype = PickPointGeometryTool

        self.signalspy = QSignalSpy(self.widget.geometries_changed)

        self.point1 = QgsPointXY(200, -199)
        self.point2 = QgsPointXY(300, -299)

    def test_start_picking_map(self) -> None:
        # Test if properly initialized
        assert self.widget.pick_mode == 0

        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1  # == self.widget.PICK_MAP
        # Test if mapTool set
        assert type(self.canvas.mapTool()) == self.tooltype

        assert len(self.signalspy) == 1  # clear_geometries() called

    def test_stop_picking(self) -> None:
        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

        assert len(self.signalspy) == 0  # No signals should be sent

    def test_start_and_stop_picking(self) -> None:
        self.widget.start_picking_map()

        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

        self.widget.stop_picking()

        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

        assert len(self.signalspy) == 1  # clear_geometries() called

    def test_on_picked_clicked(self) -> None:
        """No ctrl_click, not finished"""
        self.widget.start_picking_map()
        self.widget.on_picked([self.point1], True, False, False)
        self.widget.on_picked([self.point2], True, False, False)

        assert len(self.widget.geometries) == 2
        assert self.widget.geometries[0] == self.point1
        assert self.widget.geometries[1] == self.point2

        assert len(self.widget.markers) == 2
        assert type(self.widget.markers[0]) == QgsVertexMarker
        assert self.widget.temp_geometry_index == -1

        # Assert picking stopped (no CTRL click)
        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

        assert len(self.signalspy) == 3

    def test_on_picked_ctrl_clicked(self) -> None:
        """ctrl_click, not finished"""
        self.widget.start_picking_map()
        self.widget.on_picked([self.point1], True, True, False)
        self.widget.on_picked([self.point2], True, True, False)

        assert len(self.widget.geometries) == 2
        assert self.widget.geometries[0] == self.point1
        assert self.widget.geometries[1] == self.point2

        assert len(self.widget.markers) == 2
        assert type(self.widget.markers[0]) == QgsVertexMarker
        assert self.widget.temp_geometry_index == -1

        # Assert still picking
        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

        assert len(self.signalspy) == 3

    def test_on_picked_ctrl_clicked_finished(self) -> None:
        """ctrl_click, finished"""
        self.widget.start_picking_map()
        self.widget.on_picked([self.point1], True, True, False)
        self.widget.on_picked([self.point2], True, True, True)

        assert len(self.widget.geometries) == 2
        assert self.widget.geometries[0] == self.point1
        assert self.widget.geometries[1] == self.point2

        assert len(self.widget.markers) == 2
        assert type(self.widget.markers[0]) == QgsVertexMarker
        assert self.widget.temp_geometry_index == -1

        # Assert picking stopped
        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

        assert len(self.signalspy) == 3

    def test_on_picked_ctrl_clicked_then_clicked(self) -> None:
        """1st ctrl_click, 2nd not ctrl_click"""
        self.widget.start_picking_map()
        self.widget.on_picked([self.point1], True, True, False)
        self.widget.on_picked([self.point2], True, False, False)

        assert len(self.widget.geometries) == 2
        assert self.widget.geometries[0] == self.point1
        assert self.widget.geometries[1] == self.point2

        assert len(self.widget.markers) == 2
        assert type(self.widget.markers[0]) == QgsVertexMarker
        assert self.widget.temp_geometry_index == -1

        # Assert picking stopped
        assert self.widget.pick_mode == 0
        assert type(self.canvas.mapTool()) == type(None)

        assert len(self.signalspy) == 3

    def test_on_picked_mouse_move(self) -> None:
        """1st ctrl_click, then just move mouse."""
        self.widget.start_picking_map()
        self.widget.on_picked([self.point1], True, True, False)
        self.widget.on_picked([self.point2], False, False, False)

        assert len(self.widget.geometries) == 2
        assert self.widget.geometries[0] == self.point1
        assert self.widget.geometries[1] == self.point2

        # No marker drawn for moving the mouse
        assert len(self.widget.markers) == 1
        assert type(self.widget.markers[0]) == QgsVertexMarker
        assert self.widget.temp_geometry_index == 1

        # Assert still picking
        assert self.widget.pick_mode == 1
        assert type(self.canvas.mapTool()) == self.tooltype

        assert len(self.signalspy) == 3

    def test_clear_geometries(self) -> None:
        self.widget.on_picked([self.point1], True, True, False)
        self.widget.on_picked([self.point2], False, False, False)
        self.widget.clear_geometries()

        assert self.widget.geometries == []
        assert self.widget.markers == []
        assert self.widget.temp_geometry_index == -1

        assert len(self.signalspy) == 3
