from __future__ import annotations

from typing import Iterator

import numpy as np
import pytest
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsLineString,
    QgsMeshDatasetIndex,
    QgsMeshLayer,
    QgsPoint,
    QgsPointXY,
    QgsProfileIdentifyContext,
    QgsProfilePoint,
    QgsProfileRequest,
    QgsProject,
)
from qgis.gui import QgsElevationProfileCanvas
from qgis.PyQt.QtCore import QEventLoop, QTimer
from qgis.PyQt.QtWidgets import QComboBox, QToolBar, QVBoxLayout, QWidget

from imodqgis.elevation_profile.manager import COMBO
from imodqgis.elevation_profile.mesh import LayeredMesh
from imodqgis.elevation_profile.profile import LayeredGenerator, LayeredResults
from imodqgis.elevation_profile.section import Cut, Faces, layered_groups, variables


def grid(n: int = 4, clockwise: bool = False) -> Faces:
    """n x n squares of 10 m; face number = row * n + column."""
    xy = np.arange(n + 1) * 10.0
    x, y = (a.ravel() for a in np.meshgrid(xy, xy))
    faces = []
    for row in range(n):
        for column in range(n):
            a = row * (n + 1) + column
            face = [a, a + 1, a + n + 2, a + n + 1]
            faces.append(face[::-1] if clockwise else face)
    return Faces(x, y, faces)


def check(cut: Cut, faces: list[int], limits: list[float]) -> None:
    assert cut.face.tolist() == faces
    np.testing.assert_allclose(cut.start, limits[:-1], atol=1e-6)
    np.testing.assert_allclose(cut.end, limits[1:], atol=1e-6)


@pytest.mark.parametrize("clockwise", [False, True])
def test_cut_straight_line(clockwise: bool) -> None:
    cut = grid(clockwise=clockwise).cut([(5, 5), (35, 5)], [0, 30])
    check(cut, [0, 1, 2, 3], [0, 5, 15, 25, 30])


def test_cut_line_from_outside() -> None:
    cut = grid().cut([(-20, 15), (100, 15)], [0, 120])
    check(cut, [4, 5, 6, 7], [20, 30, 40, 50, 60])


def test_cut_line_with_corner() -> None:
    cut = grid().cut([(5, 5), (25, 5), (25, 25)], [0, 20, 40])
    check(cut, [0, 1, 2, 2, 6, 10], [0, 5, 15, 20, 25, 35, 40])


def test_cut_along_an_edge_gives_one_face() -> None:
    cut = grid().cut([(0, 10), (40, 10)], [0, 40])
    assert len(cut.face) == 4
    np.testing.assert_allclose(cut.end - cut.start, 10)


def test_cut_mixed_faces() -> None:
    faces = Faces([0, 10, 10, 0, 20], [0, 0, 10, 10, 0], [[0, 1, 2, 3], [1, 4, 2]])
    check(faces.cut([(0, 5), (30, 5)], [0, 30]), [0, 1], [0, 10, 15])


def test_layered_groups() -> None:
    names = {0: "Bed", 1: "cl_layer_1", 2: "cl_layer_2", 3: "top_layer_1", 4: "bottom_layer_1"}
    groups = layered_groups(names)
    assert groups["cl"] == {1: 1, 2: 2}
    assert variables(groups) == ["cl"]
    assert variables({"cl": {1: 0}}) == []


def results_along(layer: QgsMeshLayer, line: QgsLineString) -> LayeredResults:
    request = QgsProfileRequest(line.clone())  # QGIS deletes it with the request
    request.setCrs(layer.crs())
    generator = LayeredGenerator(LayeredMesh(layer), request)
    assert generator.generateProfile()
    return generator.takeResults()


def diagonal(layer: QgsMeshLayer) -> QgsLineString:
    e = layer.extent()
    return QgsLineString(
        [
            QgsPoint(e.xMinimum() + 0.013 * e.width(), e.yMinimum() + 0.027 * e.height()),
            QgsPoint(e.xMinimum() + 0.961 * e.width(), e.yMinimum() + 0.893 * e.height()),
        ]
    )


def test_values_are_those_of_qgis(mesh_layer: QgsMeshLayer) -> None:
    line = diagonal(mesh_layer)
    results = results_along(mesh_layer, line)
    groups = results.mesh.groups
    assert results.numbers == [1, 2, 3, 4, 5]
    assert len(results.cut.face) > 10
    mesh_layer.updateTriangularMesh()
    middles = (results.cut.start + results.cut.end) / 2
    for column, middle in enumerate(middles):
        point = line.interpolatePoint(middle)
        for row, number in enumerate(results.numbers):
            for name, values in (
                ("top", results.tops),
                ("bottom", results.bottoms),
                (results.variable, results.values),
            ):
                index = QgsMeshDatasetIndex(groups[name][number], 0)
                value = mesh_layer.datasetValue(index, QgsPointXY(point.x(), point.y()), 0)
                assert values[row, column] == pytest.approx(value.scalar(), rel=1e-5)


def test_identify_and_export(mesh_layer: QgsMeshLayer) -> None:
    results = results_along(mesh_layer, diagonal(mesh_layer))
    column = len(results.cut.face) // 2
    distance = (results.cut.start[column] + results.cut.end[column]) / 2
    height = (results.tops[2, column] + results.bottoms[2, column]) / 2
    found = results.identify(
        QgsProfilePoint(distance, height), QgsProfileIdentifyContext()
    )
    assert found[0].results()[0]["layer"] == 3
    assert results.identify(QgsProfilePoint(-1.0, height), QgsProfileIdentifyContext()) == []

    features = results.asFeatures(Qgis.ProfileExportType.Profile2D)
    assert len(features) == int(results.drawn.sum()) > 0
    area = sum(feature.geometry.area() for feature in features)
    width = results.cut.end - results.cut.start
    thickness = np.where(results.drawn, results.tops - results.bottoms, 0)
    assert area == pytest.approx(float((thickness * width).sum()))


@pytest.fixture
def canvas(mesh_layer: QgsMeshLayer) -> Iterator[QgsElevationProfileCanvas]:
    """A panel like the one of QGIS: a toolbar with the canvas."""
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addWidget(QToolBar())
    canvas = QgsElevationProfileCanvas(None)
    layout.addWidget(canvas)
    window.resize(800, 500)
    window.show()
    canvas.setProject(QgsProject.instance())
    canvas.setCrs(mesh_layer.crs())
    if hasattr(canvas, "setSources"):  # QGIS 4
        canvas.setSources(QgsApplication.profileSourceRegistry().profileSources())
    else:
        canvas.setLayers([mesh_layer])
    canvas.setProfileCurve(diagonal(mesh_layer))
    try:
        yield canvas
    finally:
        window.close()
        window.deleteLater()


def wait(milliseconds: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def test_panel_draws_the_layers(
    canvas: QgsElevationProfileCanvas, mesh_layer: QgsMeshLayer, monkeypatch
) -> None:
    drawn = []
    render = LayeredResults.renderResults

    def count(self, context):
        drawn.append(self.variable)
        render(self, context)

    monkeypatch.setattr(LayeredResults, "renderResults", count)
    canvas.refresh()
    wait(1000)
    assert drawn and set(drawn) == {"data"}

    combo = canvas.parentWidget().findChild(QComboBox, COMBO)
    assert [combo.itemText(i) for i in range(combo.count())] == ["data", "thickness"]

    drawn.clear()
    combo.setCurrentText("thickness")
    combo.activated.emit(combo.currentIndex())
    wait(1000)
    assert set(drawn) == {"thickness"}
    group = mesh_layer.rendererSettings().activeScalarDatasetGroup()
    name = mesh_layer.datasetGroupMetadata(QgsMeshDatasetIndex(group, 0)).name()
    assert name.startswith("thickness_layer_")


def test_source_follows_the_project(mesh_layer: QgsMeshLayer) -> None:
    registry = QgsApplication.profileSourceRegistry()
    assert len(registry.profileSources()) == 1
    clone = mesh_layer.clone()
    QgsProject.instance().addMapLayer(clone)
    assert len(registry.profileSources()) == 2
    QgsProject.instance().removeMapLayer(clone.id())
    assert len(registry.profileSources()) == 1
