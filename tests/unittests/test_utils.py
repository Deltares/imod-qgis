from __future__ import annotations

from pathlib import Path

import pytest
from qgis.core import QgsMeshLayer

from imodqgis.utils.layers import (
    get_group_names,
    get_layer_idx,
    groupby_layer,
    groupby_variable,
)
from imodqgis.utils.pathing import get_configdir
from imodqgis.utils.temporal import get_group_is_temporal, is_temporal_meshlayer


class TestUtilsLayer:
    @pytest.fixture(autouse=True)
    def expected_data(self) -> None:
        self.expected_indexes = list(range(22))
        self.expected_group_names = [
            "bottom_layer_1",
            "bottom_layer_2",
            "bottom_layer_3",
            "bottom_layer_4",
            "bottom_layer_5",
            "data_layer_1",
            "data_layer_2",
            "data_layer_3",
            "data_layer_4",
            "data_layer_5",
            "face_x",
            "face_y",
            "thickness_layer_1",
            "thickness_layer_2",
            "thickness_layer_3",
            "thickness_layer_4",
            "thickness_layer_5",
            "top_layer_1",
            "top_layer_2",
            "top_layer_3",
            "top_layer_4",
            "top_layer_5",
        ]

        self.expected_variables = ["bottom", "data", "thickness", "top"]
        self.expected_layers = ["layer_1", "layer_2", "layer_3", "layer_4", "layer_5"]

    def test_get_group_names(self, mesh_layer: QgsMeshLayer) -> None:
        indexes, group_names = get_group_names(mesh_layer)
        assert indexes == self.expected_indexes
        assert group_names == self.expected_group_names

    def test_groupby_variable(self) -> None:
        gb_var = groupby_variable(self.expected_group_names, self.expected_indexes)

        assert list(gb_var.keys()) == self.expected_variables

        expected_layers = [str(i + 1) for i in range(5)]
        for d in gb_var.values():
            assert list(d.keys()) == expected_layers

    def test_groupby_layers(self) -> None:
        gb_lay = groupby_layer(self.expected_group_names)

        assert list(gb_lay.keys()) == self.expected_layers

        for key in self.expected_layers:
            expected_values = [f"{var}_{key}" for var in self.expected_variables]
            assert gb_lay[key] == expected_values

    def test_get_layer_idx(self) -> None:
        layer_indexes = [
            get_layer_idx(layer_name) for layer_name in self.expected_layers
        ]

        expected_layer_indexes = [i + 1 for i in range(5)]

        assert layer_indexes == expected_layer_indexes


class TestUtilsTemporal:
    def test_get_group_is_temporal(self, mesh_layer: QgsMeshLayer) -> None:

        expected = ([False] * 5) + ([True] * 5) + ([False] * 12)
        assert get_group_is_temporal(mesh_layer) == expected

    def test_is_temporal_meshlayer(self, mesh_layer: QgsMeshLayer) -> None:

        assert is_temporal_meshlayer(mesh_layer)


@pytest.mark.parametrize(
    "system,env_var,directory",
    [
        ("Linux", "HOME", ".imod-qgis"),
        ("Darwin", "HOME", ".imod-qgis"),
        ("Windows", "APPDATA", "imod-qgis"),
    ],
)
def test_get_configdir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    system: str,
    env_var: str,
    directory: str,
) -> None:
    monkeypatch.setattr("platform.system", lambda: system)
    monkeypatch.setenv(env_var, str(tmp_path))
    configdir = get_configdir()
    assert configdir == tmp_path / directory
    assert configdir.is_dir()
