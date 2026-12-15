from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from qgis.core import QgsDataSourceUri
from qgis.gui import QgisInterface
from qgis.PyQt.QtCore import Qt

from imodqgis.nhi_data import provider_metadata
from imodqgis.nhi_data.nhi_data_dialog import ImodNhiDataDialog

SERVICE_URL = "https://qgis.nhi.fourdigits.nl/ows/?MAP=/projects/NHI/NHI_v1.8.qgs"
WCS = b"""<WCS_Capabilities version="1.0.0" xmlns="http://www.opengis.net/wcs">
  <ContentMetadata>
    <CoverageOfferingBrief>
      <name>IBRAHYM_GHG_1996-2011</name>
      <label>GHG 1996-2011 (m-mv)</label>
      <description>Groundwater level</description>
    </CoverageOfferingBrief>
  </ContentMetadata>
</WCS_Capabilities>"""
WFS = b"""<WFS_Capabilities version="1.1.0" xmlns="http://www.opengis.net/wfs">
  <FeatureTypeList>
    <Operations><Operation>Query</Operation></Operations>
    <FeatureType>
      <Name>BOFEK_(2020)</Name>
      <Title>BOFEK (2020)</Title>
      <Abstract>Soil physical units</Abstract>
      <DefaultSRS>EPSG:28992</DefaultSRS>
    </FeatureType>
  </FeatureTypeList>
</WFS_Capabilities>"""
WMS = b"""<WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
  <Capability>
    <Request><GetMap><Format>image/png</Format></GetMap></Request>
    <Layer>
      <Title>NHI database</Title>
      <Layer>
        <Name>Models</Name>
        <Title>Models</Title>
        <Layer>
          <Name>LHM_TOP_L1</Name>
          <Title>Top layer 1</Title>
          <Abstract>Top of model layer</Abstract>
          <Style><Name>default</Name><Title>default</Title></Style>
        </Layer>
      </Layer>
    </Layer>
  </Capability>
</WMS_Capabilities>"""
RESPONSES = {"wcs": WCS, "wfs": WFS, "wms": WMS}


@pytest.fixture
def capabilities(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(url: str, **kwargs: Any) -> io.BytesIO:
        query = parse_qs(urlsplit(url).query)
        assert query["MAP"] == ["/projects/NHI/NHI_v1.8.qgs"]
        assert query["request"] == ["GetCapabilities"]
        assert query["service"][0] in ("WMS", "WCS", "WFS")
        return io.BytesIO(RESPONSES[query["service"][0].lower()])

    monkeypatch.setattr(provider_metadata.urllib.request, "urlopen", urlopen)


def test_wcs_100_metadata(capabilities: None) -> None:
    layers = provider_metadata.wcs_metadata(SERVICE_URL, "1.0.0")
    assert layers == [{
        "abstract": "Groundwater level",
        "crs": "EPSG:28992",
        "format": "GeoTIFF",
        "identifier": "IBRAHYM_GHG_1996-2011",
        "service": "wcs",
        "title": "GHG 1996-2011 (m-mv)",
        "url": SERVICE_URL,
        "version": "1.0.0",
    }]


def test_wfs_110_metadata(capabilities: None) -> None:
    layers = provider_metadata.wfs_metadata(SERVICE_URL, "1.1.0")
    assert layers == [{
        "abstract": "Soil physical units",
        "crs": "EPSG:28992",
        "title": "BOFEK (2020)",
        "typename": "BOFEK_(2020)",
        "service": "wfs",
        "url": SERVICE_URL,
        "version": "1.1.0",
    }]


def test_wcs_100_preserves_coverage_identifier(monkeypatch: pytest.MonkeyPatch) -> None:
    response = WCS.replace(b"IBRAHYM_GHG_1996-2011", b"model__top")
    monkeypatch.setattr(
        provider_metadata.urllib.request, "urlopen",
        lambda *args, **kwargs: io.BytesIO(response),
    )
    layers = provider_metadata.wcs_metadata(SERVICE_URL, "1.0.0")
    assert layers[0]["identifier"] == "model__top"


def test_wms_nested_layers_without_legend(capabilities: None) -> None:
    layers = provider_metadata.wms_metadata(SERVICE_URL, "1.3.0")
    assert [layer["layers"] for layer in layers] == ["Models", "LHM_TOP_L1"]
    assert layers[1]["title"] == "Top layer 1"
    assert layers[1]["abstract"] == "Top of model layer"
    assert layers[1]["format"] == "image/png"


@pytest.mark.parametrize(
    "service, response, expected",
    [
        (
            "wcs",
            b"""<WCS_Capabilities version="2.0.1"
                xmlns="http://www.opengis.net/wcs/2.0"
                xmlns:ows="http://www.opengis.net/ows/2.0">
              <Contents><CoverageSummary>
                <CoverageId>model__top</CoverageId>
                <ows:Title>Top</ows:Title>
              </CoverageSummary></Contents>
            </WCS_Capabilities>""",
            {"identifier": "model:top", "version": "2.0.1"},
        ),
        (
            "wfs",
            b"""<WFS_Capabilities version="2.0.0"
                xmlns="http://www.opengis.net/wfs/2.0">
              <FeatureTypeList><FeatureType>
                <Name>model:soil</Name><Title>Soil</Title>
                <DefaultCRS>urn:ogc:def:crs:EPSG::28992</DefaultCRS>
              </FeatureType></FeatureTypeList>
            </WFS_Capabilities>""",
            {"typename": "model:soil", "crs": "EPSG:28992", "version": "2.0.0"},
        ),
    ],
)
def test_version_2_metadata_and_urls_without_query(
    monkeypatch: pytest.MonkeyPatch,
    service: str,
    response: bytes,
    expected: dict[str, str],
) -> None:
    def urlopen(url: str, **kwargs: Any) -> io.BytesIO:
        query = parse_qs(urlsplit(url).query)
        assert query["service"] == [service.upper()]
        assert query["request"] == ["GetCapabilities"]
        return io.BytesIO(response)

    monkeypatch.setattr(provider_metadata.urllib.request, "urlopen", urlopen)
    layers = getattr(provider_metadata, f"{service}_metadata")(
        "https://example.test/ows", expected["version"]
    )
    assert len(layers) == 1
    for key, value in expected.items():
        assert layers[0][key] == value


@pytest.mark.parametrize("service", ["wcs", "wfs", "wms"])
def test_capabilities_service_error_is_explicit(
    monkeypatch: pytest.MonkeyPatch, service: str
) -> None:
    response = b"""<ServiceExceptionReport>
        <ServiceException>Project unavailable</ServiceException>
    </ServiceExceptionReport>"""
    monkeypatch.setattr(
        provider_metadata.urllib.request, "urlopen",
        lambda *args, **kwargs: io.BytesIO(response),
    )
    with pytest.raises(ValueError, match="Project unavailable"):
        getattr(provider_metadata, f"{service}_metadata")(SERVICE_URL, "1.0.0")


def test_old_cache_is_replaced_by_new_service_metadata(
    capabilities: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    qgis_iface: QgisInterface,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    configdir = tmp_path / "imod-qgis"
    configdir.mkdir()
    monkeypatch.setattr(provider_metadata, "get_configdir", lambda: configdir)
    monkeypatch.setattr(
        "imodqgis.nhi_data.nhi_data_dialog.get_configdir",
        lambda: configdir,
    )
    (configdir / "nhi-data-providers.json").write_text(json.dumps([{
        "service": "wms", "title": "Retired layer", "abstract": "",
        "url": "https://geoserver.data.nhi.nu/geoserver/ows",
    }]))
    dialog = ImodNhiDataDialog(qgis_iface)
    try:
        assert dialog.data_model.rowCount() == 4
        layers = [
            dialog.data_model.item(row, 0).data(Qt.ItemDataRole.UserRole)
            for row in range(dialog.data_model.rowCount())
        ]
        assert all(layer["url"] == SERVICE_URL for layer in layers)
        # A second opening must use the new cache, not fetch again.
        monkeypatch.setattr(
            provider_metadata.urllib.request, "urlopen",
            Mock(side_effect=AssertionError("Unexpected network request")),
        )
        cached_dialog = ImodNhiDataDialog(qgis_iface)
        try:
            assert cached_dialog.data_model.rowCount() == 4
        finally:
            cached_dialog.close()
    finally:
        dialog.close()


@pytest.mark.parametrize("service", ["wms", "wcs", "wfs"])
def test_add_layer_preserves_project_url(
    monkeypatch: pytest.MonkeyPatch, service: str
) -> None:
    layer = {
        "service": service,
        "title": "NHI layer",
        "abstract": "",
        "url": SERVICE_URL,
        "version": {"wms": "1.3.0", "wcs": "1.0.0", "wfs": "1.1.0"}[service],
        "crs": "EPSG:28992",
        "format": "GeoTIFF" if service == "wcs" else "image/png",
        "layers": "LHM_TOP_L1",
        "styles": "",
        "identifier": "IBRAHYM_GHG_1996-2011",
        "typename": "BOFEK_(2020)",
    }
    monkeypatch.setattr(
        ImodNhiDataDialog, "load_services", lambda self: self.add_row(layer)
    )
    iface = Mock()
    dialog = ImodNhiDataDialog(iface)
    try:
        dialog.table_view.selectRow(0)
        dialog.add_layer()
        if service == "wfs":
            uri_text, title, provider = iface.addVectorLayer.call_args.args
            uri = QgsDataSourceUri(uri_text)
            assert uri.param("typename") == "BOFEK_(2020)"
            assert provider == "WFS"
        else:
            uri_text, title, provider = iface.addRasterLayer.call_args.args
            uri = QgsDataSourceUri()
            uri.setEncodedUri(uri_text)
            assert uri.param("layers" if service == "wms" else "identifier") == (
                "LHM_TOP_L1" if service == "wms" else "IBRAHYM_GHG_1996-2011"
            )
            assert provider == service
        assert uri.param("url") == SERVICE_URL
        assert uri.param("version") == layer["version"]
        assert title == "NHI layer"
    finally:
        dialog.close()
