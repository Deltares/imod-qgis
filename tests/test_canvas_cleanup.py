from __future__ import annotations

from typing import Any

import pytest
from qgis.core import QgsProject, QgsVectorLayer
from qgis.gui import QgsMapToolPan


def test_canvas_unsets_map_tool_during_teardown(request: pytest.FixtureRequest) -> None:
    resources: list[Any] = []

    def check_cleanup() -> None:
        assert resources[0].mapTool() is None

    request.addfinalizer(check_cleanup)
    canvas = request.getfixturevalue("map_canvas")
    tool = QgsMapToolPan(canvas)
    canvas.setMapTool(tool)
    resources.extend((canvas, tool))
    assert canvas.mapTool() is tool


def test_bridged_canvas_removes_only_new_project_layers(
    request: pytest.FixtureRequest,
) -> None:
    project = QgsProject.instance()
    existing = QgsVectorLayer("Point", "existing test layer", "memory")
    project.addMapLayer(existing)
    existing_id = existing.id()
    added_ids: list[str] = []

    def check_cleanup() -> None:
        try:
            assert project.mapLayer(existing_id) is not None
            assert added_ids and project.mapLayer(added_ids[0]) is None
        finally:
            project.removeMapLayer(existing_id)

    request.addfinalizer(check_cleanup)
    request.getfixturevalue("bridged_canvas")
    added = QgsVectorLayer("Point", "new test layer", "memory")
    project.addMapLayer(added)
    added_ids.append(added.id())
