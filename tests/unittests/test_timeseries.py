from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest
from qgis.core import QgsFeature, QgsMeshLayer, QgsPointXY, QgsVectorLayer
from qgis.PyQt.QtGui import QColor, QHideEvent, QPainter, QPicture

from imodqgis.timeseries.timeseries_widget import (
    ImodTimeSeriesWidget,
    timeseries_x_data,
    timeseries_y_data,
)

# TODO: Create TestTimeseriesIpf


def get_axis_ticklabels(axis_item: Any) -> list[str]:
    """
    Helper function to safely get axis ticklabels, as pyqtgraph does not provide
    one (only setTicklabels). tickStrings() requires extra arguments, which are
    taken care of in generateDrawSpecs().
    https://pyqtgraph.readthedocs.io/en/latest/_modules/pyqtgraph/graphicsItems/AxisItem.html
    """
    axis_item.linkedView().prepareForPaint()
    picture = QPicture()
    painter = QPainter(picture)
    specs = axis_item.generateDrawSpecs(painter)

    dateaxis_ticklabels = [spec[2] for spec in specs[2]]
    painter.end()
    return dateaxis_ticklabels


def test_sync_table_data_reads_selected_timeseries(
    timeseries_widget: ImodTimeSeriesWidget,
) -> None:
    widget = timeseries_widget
    widget.clear()

    layer = QgsVectorLayer(
        "None?field=station:string&field=observed:string&field=value:double",
        "observations",
        "memory",
    )
    layer.temporalProperties().setStartField("observed")
    features = []
    for attributes in [
        ["A", "2024-01-01", 1.5],
        ["A", "2024-01-02", 2.5],
        ["B", "2024-01-01", 3.5],
    ]:
        feature = QgsFeature(layer.fields())
        feature.setAttributes(attributes)
        features.append(feature)
    added, features = layer.dataProvider().addFeatures(features)
    assert added
    layer.selectByIds([features[0].id()])
    widget.id_selection_box.clear()
    widget.id_selection_box.addItem("station")

    widget.sync_table_data(layer)

    assert set(widget.dataframes) == {'A'}
    result = widget.dataframes["A"]
    assert list(result['value']) == [1.5, 2.5]
    assert list(result.index) == [pd.Timestamp('2024-01-01'), pd.Timestamp('2024-01-02')]
    assert result.index.name == 'observed'


class TestTimeseriesMesh:
    @pytest.fixture(autouse=True)
    def setup_resources(
        self, timeseries_widget: ImodTimeSeriesWidget, mesh_layer: QgsMeshLayer
    ) -> None:
        self.widget = timeseries_widget
        self.mesh = mesh_layer
        # datasetValue() requires cached mesh, so we have to call this method to
        # cache the mesh
        self.mesh.updateTriangularMesh()

        self.point = QgsPointXY(43.67054079696396229, 49.67836812144211933)
        self.group_nr = 5
        self.n_timesteps = 5

        self.widget.point_picker.geometries = [self.point]
        self.widget.load_mesh_data(self.mesh)

        self.expected_datetime_index = pd.DatetimeIndex(
            ["2018-01-01", "2018-01-02", "2018-01-03", "2018-01-04", "2018-01-05"],
            dtype="datetime64[ns]",
            freq=None,
            name="time",
        )
        self.expected_key = "tri-time-test.nc point 1 data"

        self.expected_x_data = np.array(
            [1.5147648e9, 1.5148512e9, 1.5149376e9, 1.5150240e9, 1.5151104e9]
        )
        self.expected_y_data = np.array(
            [0.45458985, 1.41937719, 1.77983244, 1.95104218, 2.86607693]
        )

        self.expected_x_ticklabels_large = [
            "Mon 01",
            "Tue 02",
            "Wed 03",
            "Thu 04",
            "Fri 05",
        ]  # ticklabels on large window
        self.expected_x_ticklabels_small = [
            "Jan",
            "02",
            "03",
            "04",
            "05",
        ]  # ticklabels on small window

    def test_hide_stops_picking_and_clears_data(self) -> None:
        self.widget.hideEvent(QHideEvent())
        assert self.widget.dataframes == {}
        assert self.widget.point_picker.geometries == []

    def test_timeseries_x_data(self) -> None:

        times = timeseries_x_data(self.mesh, self.group_nr)

        assert len(times) == 5
        assert times.equals(self.expected_datetime_index)

    def test_timeseries_y_data(self) -> None:

        data = timeseries_y_data(self.mesh, self.point, self.group_nr, self.n_timesteps)

        assert len(data) == self.n_timesteps
        assert np.all(np.isclose(data, self.expected_y_data))

    def test_load_mesh_data_empty(self) -> None:
        self.widget.clear()  # Clear first
        self.widget.load_mesh_data(self.mesh)

        assert len(self.widget.dataframes) == 0
        assert self.widget.dataframes == {}

    def test_load_mesh_data(self) -> None:

        # Clear and add point geometry again to test load_mesh_data in isolation
        self.widget.clear()
        self.widget.point_picker.geometries = [self.point]

        self.widget.load_mesh_data(self.mesh)

        expected_dataframe = pd.DataFrame(
            index=self.expected_datetime_index, data=self.expected_y_data, columns=["1"]
        )

        keys = list(self.widget.dataframes.keys())

        assert len(keys) == 1
        assert keys == [self.expected_key]

        dataframe = self.widget.dataframes[self.expected_key]

        assert dataframe.columns == ['1']

        # Because data is float, we have to compensate for floating point errors
        data_match = np.all(np.isclose(expected_dataframe["1"], dataframe["1"]))

        assert data_match

    def test_on_layer_changed(self) -> None:
        self.widget.layer_selection.setLayer(self.mesh)

        checkboxes = self.widget.multi_variable_selection.menu_datasets.checkboxes
        checkboxes_checked = [checkbox.isChecked() for checkbox in checkboxes]
        # By default first checkbox should be checked
        expected_checkboxes_checked = [True, False, False, False, False]

        expected_variables_indexes = {"1": 5, "2": 6, "3": 7, "4": 8, "5": 9}

        assert len(checkboxes) == 5
        assert checkboxes_checked == expected_checkboxes_checked
        assert self.widget.variables_indexes['data'] == expected_variables_indexes

    def test_visibility_widgets(self) -> None:
        # set layer to ensure on_layer_changed() is called
        self.widget.layer_selection.setLayer(self.mesh)

        assert not self.widget.id_label.isVisible()
        assert not self.widget.id_selection_box.isVisible()
        assert self.widget.variable_selection.isVisible()
        assert self.widget.multi_variable_selection.isEnabled()
        assert self.widget.multi_variable_selection.text() == 'Layers: '

    def test_set_variable_layernumbers(self) -> None:
        self.widget.set_variable_layernumbers()

        layers = self.widget.multi_variable_selection.menu_datasets.variables
        expected_layers = ["1", "2", "3", "4", "5"]

        assert len(layers) == 5
        assert layers == expected_layers

    def test_draw_timeseries(self) -> None:
        dataframe = pd.DataFrame(
            index=self.expected_datetime_index, data=self.expected_y_data, columns=["1"]
        )

        series = dataframe["1"]
        color = QColor(0, 0, 0, 255)

        self.widget.draw_timeseries(series, color)

        x_data_matches = np.all(
            np.isclose(self.expected_x_data, self.widget.curves[0].xData)
        )
        y_data_matches = np.all(
            np.isclose(self.expected_y_data, self.widget.curves[0].yData)
        )

        axis_item = self.widget.plot_widget.getAxis("bottom")
        ticklabels = get_axis_ticklabels(axis_item)

        correct_ticklabels = (ticklabels == self.expected_x_ticklabels_large) | (
            ticklabels == self.expected_x_ticklabels_small
        )

        assert len(self.widget.curves) == 1
        assert x_data_matches
        assert y_data_matches
        assert correct_ticklabels

    def test_draw_timeseries_markers_follow_checkbox(self) -> None:
        series = pd.Series(self.expected_y_data, index=self.expected_datetime_index)
        color = QColor(0, 0, 0, 255)

        self.widget.marker_checkbox.setChecked(False)
        self.widget.draw_timeseries(series, color)
        assert self.widget.curves[-1].opts["symbol"] is None

        self.widget.marker_checkbox.setChecked(True)
        self.widget.draw_timeseries(series, color)
        assert self.widget.curves[-1].opts["symbol"] == "+"

    def test_toggle_markers_updates_existing_curves(self) -> None:
        self.widget.marker_checkbox.setChecked(False)
        self.widget.draw_plot()
        assert len(self.widget.curves) > 0
        assert all(curve.opts["symbol"] is None for curve in self.widget.curves)

        self.widget.marker_checkbox.setChecked(True)
        assert all(curve.opts["symbol"] == "+" for curve in self.widget.curves)

        self.widget.marker_checkbox.setChecked(False)
        assert all(curve.opts["symbol"] is None for curve in self.widget.curves)

    def test_draw_plot(self) -> None:
        self.widget.draw_plot()

        x_data_matches = np.all(
            np.isclose(self.expected_x_data, self.widget.curves[0].xData)
        )
        y_data_matches = np.all(
            np.isclose(self.expected_y_data, self.widget.curves[0].yData)
        )

        axis_item = self.widget.plot_widget.getAxis("bottom")
        ticklabels = get_axis_ticklabels(axis_item)

        correct_ticklabels = (ticklabels == self.expected_x_ticklabels_large) | (
            ticklabels == self.expected_x_ticklabels_small
        )

        assert len(self.widget.curves) == 1
        assert x_data_matches
        assert y_data_matches
        assert correct_ticklabels

    def test_clear(self) -> None:
        self.widget.clear()

        assert self.widget.dataframes == {}
        assert self.widget.point_picker.geometries == []

    def test_clear_plot(self) -> None:
        # Draw plot first, then clear it to test if clear_plot works.
        self.widget.draw_plot()
        self.widget.clear_plot()

        assert self.widget.names == []
        assert self.widget.curves == []
        assert self.widget.pens == []
