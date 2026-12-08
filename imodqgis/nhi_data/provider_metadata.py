# Copyright © 2021 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
import json
import urllib.request
from typing import Dict, List
from urllib.parse import urlencode
from xml.etree.ElementTree import XML, Element

from imodqgis.utils.pathing import get_configdir

SERVICE_URL = "https://qgis.nhi.fourdigits.nl/ows/?MAP=/projects/NHI/NHI_v1.8.qgs"
CACHE_FILENAME = "nhi-data-providers-fourdigits.json"
PROVIDERS = [
    (SERVICE_URL, "wcs", "1.0.0"),
    (SERVICE_URL, "wfs", "1.1.0"),
    (SERVICE_URL, "wms", "1.3.0"),
]
NAMESPACES = {
    "wcs": "http://www.opengis.net/wcs/2.0",
    "wcs1": "http://www.opengis.net/wcs",
    "ows": "http://www.opengis.net/ows/2.0",
    "wfs": "http://www.opengis.net/wfs/2.0",
    "wfs1": "http://www.opengis.net/wfs",
    "wms": "http://www.opengis.net/wms",
}


def _get_capabilities(url: str, service: str, version: str) -> Element:
    query = urlencode(
        {"service": service.upper(), "version": version, "request": "GetCapabilities"}
    )
    separator = "&" if "?" in url else "?"
    if not url.startswith("https"):
        raise ValueError(f"URL must start with https: {url}")
    with urllib.request.urlopen(f"{url}{separator}{query}", timeout=30) as response:
        content = response.read()
    # GetCapabilities responses never contain a DTD; rejecting it prevents
    # entity-expansion attacks, which the stdlib XML parser does not guard against.
    if b"<!DOCTYPE" in content.upper():
        raise ValueError(f"Unexpected DOCTYPE in NHI GetCapabilities response: {url}")
    root = XML(content)
    if root.tag.rsplit("}", 1)[-1] != f"{service.upper()}_Capabilities":
        raise ValueError(
            f"NHI {service.upper()} GetCapabilities failed at {url}: "
            f"{' '.join(root.itertext()).strip()}"
        )
    return root


def wcs_metadata(url: str, version: str) -> List[Dict]:
    root = _get_capabilities(url, "wcs", version)
    version = root.get("version", version)
    if version.startswith("1."):
        contents_xml = root.find("wcs1:ContentMetadata", NAMESPACES)
        title_tag = "wcs1:label"
        abstract_tag = "wcs1:description"
        identifier_tag = "wcs1:name"
    else:
        contents_xml = root.find("wcs:Contents", NAMESPACES)
        title_tag = "ows:Title"
        abstract_tag = "ows:Abstract"
        identifier_tag = "wcs:CoverageId"
    if contents_xml is None:
        raise ValueError(f"No WCS coverage metadata found at {url}")
    metadata = []
    for layer_xml in contents_xml:
        identifier = layer_xml.findtext(identifier_tag, "", NAMESPACES)
        if not version.startswith("1."):
            identifier = identifier.replace("__", ":")
        d = {
            "abstract": layer_xml.findtext(abstract_tag, "", NAMESPACES),
            "crs": "EPSG:28992",
            "format": "GeoTIFF",
            "identifier": identifier,
            "service": "wcs",
            "title": layer_xml.findtext(title_tag, "", NAMESPACES),
            "url": url,
            "version": version,
        }
        metadata.append(d)
    return metadata


def wfs_metadata(url: str, version: str) -> List[Dict]:
    root = _get_capabilities(url, "wfs", version)
    version = root.get("version", version)
    prefix = "wfs1" if version.startswith("1.") else "wfs"
    crs_tag = "DefaultSRS" if version.startswith("1.") else "DefaultCRS"
    feature_types = root.find(f"{prefix}:FeatureTypeList", NAMESPACES)
    if feature_types is None:
        raise ValueError(f"No WFS feature metadata found at {url}")
    metadata = []
    for xml_layer in feature_types.findall(f"{prefix}:FeatureType", NAMESPACES):
        crs = xml_layer.findtext(f"{prefix}:{crs_tag}", "", NAMESPACES)
        if not crs:
            raise ValueError(f"No WFS coordinate reference system found at {url}")
        d = {
            "abstract": xml_layer.findtext(f"{prefix}:Abstract", "", NAMESPACES),
            "crs": f"EPSG:{crs.rsplit(':', 1)[-1]}",
            "title": xml_layer.findtext(f"{prefix}:Title", "", NAMESPACES),
            "typename": xml_layer.findtext(f"{prefix}:Name", "", NAMESPACES),
            "service": "wfs",
            "url": url,
            "version": version,
        }
        metadata.append(d)
    return metadata


def wms_metadata(url: str, version: str) -> List[Dict]:
    root = _get_capabilities(url, "wms", version)
    version = root.get("version", version)
    metadata = []
    xml_layers = root.find("wms:Capability/wms:Layer", NAMESPACES)
    if xml_layers is None:
        raise ValueError(f"No WMS layer metadata found at {url}")
    for xml_layer in xml_layers.findall(".//wms:Layer", NAMESPACES):
        name = xml_layer.findtext("wms:Name", "", NAMESPACES)
        if not name:
            continue
        d = {
            "abstract": xml_layer.findtext("wms:Abstract", "", NAMESPACES),
            "crs": "EPSG:28992",
            "format": "image/png",
            "layers": name,
            "service": "wms",
            "styles": "",
            "title": xml_layer.findtext("wms:Title", "", NAMESPACES),
            "url": url,
            "version": version,
        }
        metadata.append(d)
    return metadata


def fetch_metadata() -> None:
    functions = {
        "wcs": wcs_metadata,
        "wfs": wfs_metadata,
        "wms": wms_metadata,
    }
    metadata = []
    for url, service, version in PROVIDERS:
        metadata.extend(functions[service](url, version))

    with open(get_configdir() / CACHE_FILENAME, "w") as f:
        json.dump(metadata, f)
