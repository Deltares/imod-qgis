from __future__ import annotations

import pytest
from qgis.core import QgsProject


def test_mesh_fixture_registers_layer(request: pytest.FixtureRequest) -> None:
    project = QgsProject.instance()
    existing = set(project.mapLayers())
    added: list[str] = []

    def check_cleanup() -> None:
        assert added
        assert set(project.mapLayers()) == existing

    request.addfinalizer(check_cleanup)
    mesh = request.getfixturevalue("mesh_layer")
    added.append(mesh.id())
    assert project.mapLayer(mesh.id()) is mesh
