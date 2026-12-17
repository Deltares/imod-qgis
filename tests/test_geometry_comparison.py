import pytest
from qgis.core import QgsGeometry, QgsPointXY
from unittests.test_maptools import assert_geometries_equal


def test_geometry_comparison_checks_vertex_order() -> None:
    points = [QgsPointXY(1, 2), QgsPointXY(3, 4)]
    geometry = QgsGeometry.fromPolylineXY(points)
    assert_geometries_equal(geometry, QgsGeometry.fromPolylineXY(points))
    with pytest.raises(AssertionError):
        assert_geometries_equal(geometry, QgsGeometry.fromPolylineXY(points[::-1]))


def test_geometry_comparison_distinguishes_null_from_empty() -> None:
    with pytest.raises(AssertionError):
        assert_geometries_equal(QgsGeometry(), QgsGeometry.fromWkt("LINESTRING EMPTY"))
