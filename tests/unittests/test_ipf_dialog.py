from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator, Tuple

import pytest
from qgis.core import (
    QgsExpression,
    QgsVectorLayer,
    QgsVectorLayerTemporalProperties,
)
from qgis.gui import QgsLayerTreeMapCanvasBridge, QgsMapCanvas

from imodqgis.ipf.ipf_dialog import ImodIpfDialog, read_ipf, set_timeseries_windows

IpfDialogResources = Tuple[ImodIpfDialog, QgsMapCanvas, QgsLayerTreeMapCanvasBridge]


@pytest.fixture
def ipf_dialog_resources(
    bridged_canvas: Tuple[QgsMapCanvas, QgsLayerTreeMapCanvasBridge],
) -> Iterator[IpfDialogResources]:
    dialog = ImodIpfDialog()
    try:
        yield dialog, *bridged_canvas
    finally:
        dialog.close()


class TestCaseIpfQuotedHeader:
    @pytest.fixture(autouse=True)
    def ipf_data(
        self, ipf_quoted_header_path: Path, ipf_dialog_resources: IpfDialogResources
    ) -> None:
        self.ipffile = ipf_quoted_header_path
        self.dialog, self.canvas, self.bridge = ipf_dialog_resources

    def test_add_ipfs(self) -> None:
        self.dialog.line_edit.setText(str(self.ipffile))
        self.dialog.add_ipfs()
        self.bridge.setCanvasLayers()

        assert len(self.canvas.layers()) == 1
        layer = self.canvas.layers()[0]
        assert layer.customProperty("ipf_type") == "BOREHOLE"
        assert set(layer.customProperty("ipf_assoc_columns").split("␞")) == {
            "m,NAP.1",
            "mm,Sand median",
            "-,Extra variable",
            "-,Extra variable.1",
        }


class TestCaseIpfTimeseries:
    @pytest.fixture(autouse=True)
    def ipf_data(
        self, ipf_timeseries_path: Path, ipf_dialog_resources: IpfDialogResources
    ) -> None:
        self.ipffile = ipf_timeseries_path
        self.dialog, self.canvas, self.bridge = ipf_dialog_resources

    def test_add_ipfs(self) -> None:
        self.dialog.line_edit.setText(str(self.ipffile))
        self.dialog.add_ipfs()

        # Force update of MapCanvas
        self.bridge.setCanvasLayers()

        layer = self.canvas.layers()[0]

        # Test if added to canvas
        assert len(self.canvas.layers()) == 1
        assert type(layer) == QgsVectorLayer
        assert layer.name() == 'timeseries'

        # Test if custom properties properly set
        custom_properties = layer.customProperties()
        expected_keys = [
            "ipf_assoc_columns",
            "ipf_assoc_ext",
            "ipf_indexcolumn",
            "ipf_path",
            "ipf_type",
        ]

        assert custom_properties.keys() == expected_keys
        assert custom_properties.value('ipf_assoc_columns') == 'head'
        assert custom_properties.value('ipf_assoc_ext') == 'txt'
        assert custom_properties.value('ipf_type') == 'TIMESERIES'
        path = custom_properties.value("ipf_path")
        assert os.path.exists(path)

        # Test temporal properties
        temporal_properties = layer.temporalProperties()
        assert temporal_properties.isActive()
        assert temporal_properties.endField() == 'datetime_end'
        assert temporal_properties.startField() == 'datetime_start'
        assert temporal_properties.mode() == QgsVectorLayerTemporalProperties.ModeFeatureDateTimeStartAndEndFromFields

        # Test fields
        fields = layer.fields().toList()
        display_names = [f.displayName() for f in fields]
        assert display_names == ['x', 'y', 'id', 'datetime_start', 'datetime_end']
        assert not fields[0].isDateOrTime()
        assert not fields[1].isDateOrTime()
        assert not fields[2].isDateOrTime()
        assert fields[3].isDateOrTime()
        assert fields[4].isDateOrTime()

        # TODO Find out how to iterate over features, to test them and call the two qgsexpressions on them.

    def test_read_ipfs(self) -> None:

        layer = read_ipf(self.ipffile)

        assert type(layer) == QgsVectorLayer
        assert layer.name() == 'timeseries'

        # Test if custom properties properly set
        custom_properties = layer.customProperties()
        expected_keys = [
            "ipf_assoc_columns",
            "ipf_assoc_ext",
            "ipf_indexcolumn",
            "ipf_path",
            "ipf_type",
        ]

        assert custom_properties.keys() == expected_keys
        assert custom_properties.value('ipf_assoc_columns') == 'head'
        assert custom_properties.value('ipf_assoc_ext') == 'txt'
        assert custom_properties.value('ipf_type') == 'TIMESERIES'
        path = custom_properties.value("ipf_path")
        assert os.path.exists(path)

        # Test temporal properties
        temporal_properties = layer.temporalProperties()
        assert temporal_properties.isActive()
        assert temporal_properties.endField() == 'datetime_end'
        assert temporal_properties.startField() == 'datetime_start'
        assert temporal_properties.mode() == QgsVectorLayerTemporalProperties.ModeFeatureDateTimeStartAndEndFromFields

    def test_set_timeseries_windows(self) -> None:

        skip_lines = 6

        uri = "&".join(
            [
                f"file:///{str(self.ipffile.as_posix())}?encoding=UTF-8",
                "delimiter=,",
                "type=csv",
                "xField=field_1",
                "yField=field_2",
                f"skipLines={skip_lines}",
                "useHeader=no",
                "trimFields=yes",
                "geomType=point",
            ]
        )
        layer = QgsVectorLayer(uri, self.ipffile.stem, "delimitedtext")

        # Functions are registered during the call of this function
        set_timeseries_windows(layer, 2, "txt", self.ipffile.parent.as_posix())

        # Test if functions properly registered
        QgsExpression().isFunctionName("ipf_datetime_start")
        QgsExpression().isFunctionName("ipf_datetime_end")

        # Test temporal properties
        temporal_properties = layer.temporalProperties()
        assert temporal_properties.isActive()
        assert temporal_properties.endField() == 'datetime_end'
        assert temporal_properties.startField() == 'datetime_start'
        assert temporal_properties.mode() == QgsVectorLayerTemporalProperties.ModeFeatureDateTimeStartAndEndFromFields


class TestCaseIpfBorehole:
    @pytest.fixture(autouse=True)
    def ipf_data(
        self, ipf_borehole_path: Path, ipf_dialog_resources: IpfDialogResources
    ) -> None:
        self.ipffile = ipf_borehole_path
        self.dialog, self.canvas, self.bridge = ipf_dialog_resources

    def test_add_ipfs(self) -> None:
        self.dialog.line_edit.setText(str(self.ipffile))
        self.dialog.add_ipfs()

        # Force update of MapCanvas
        self.bridge.setCanvasLayers()

        layer = self.canvas.layers()[0]

        # Test if added to canvas
        assert len(self.canvas.layers()) == 1
        assert type(layer) == QgsVectorLayer
        assert layer.name() == 'boreholes'

        # Test if custom properties properly set
        custom_properties = layer.customProperties()
        expected_keys = [
            "ipf_assoc_columns",
            "ipf_assoc_ext",
            "ipf_indexcolumn",
            "ipf_path",
            "ipf_type",
        ]

        assert custom_properties.keys() == expected_keys
        assert custom_properties.value('ipf_assoc_columns') == 'lithology'
        assert custom_properties.value('ipf_assoc_ext') == 'txt'
        assert custom_properties.value('ipf_type') == 'BOREHOLE'
        path = custom_properties.value("ipf_path")
        assert os.path.exists(path)

        # Test temporal properties
        temporal_properties = layer.temporalProperties()
        assert not temporal_properties.isActive()

        # Test fields
        fields = layer.fields().toList()
        display_names = [f.displayName() for f in fields]
        assert display_names == ['x', 'y', 'id']
        assert not fields[0].isDateOrTime()
        assert not fields[1].isDateOrTime()
        assert not fields[2].isDateOrTime()

        # TODO Find out how to iterate over features, to test them

    def test_read_ipfs(self) -> None:
        layer = read_ipf(self.ipffile)

        assert type(layer) == QgsVectorLayer
        assert layer.name() == 'boreholes'

        # Test if custom properties properly set
        custom_properties = layer.customProperties()
        expected_keys = [
            "ipf_assoc_columns",
            "ipf_assoc_ext",
            "ipf_indexcolumn",
            "ipf_path",
            "ipf_type",
        ]

        assert custom_properties.keys() == expected_keys
        assert custom_properties.value('ipf_assoc_columns') == 'lithology'
        assert custom_properties.value('ipf_assoc_ext') == 'txt'
        assert custom_properties.value('ipf_type') == 'BOREHOLE'
        path = custom_properties.value("ipf_path")
        assert os.path.exists(path)

        # Test temporal properties
        temporal_properties = layer.temporalProperties()
        assert not temporal_properties.isActive()
