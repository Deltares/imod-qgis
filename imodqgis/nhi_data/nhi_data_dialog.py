# Copyright © 2021 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
import json
import textwrap

from qgis.core import QgsDataSourceUri
from qgis.PyQt.QtCore import QSortFilterProxyModel, Qt
from qgis.PyQt.QtGui import QStandardItem, QStandardItemModel
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QTextEdit,
    QVBoxLayout,
)

from imodqgis.nhi_data.provider_metadata import CACHE_FILENAME, fetch_metadata
from imodqgis.utils.pathing import get_configdir


class ImodNhiDataDialog(QDialog):
    def __init__(self, iface, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle("Add NHI data")
        self.iface = iface
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("service type, (part of) name")
        # QStandard Item Model
        self.data_model = QStandardItemModel()
        # Proxy model
        self.proxy_model = QSortFilterProxyModel()
        self.proxy_model.setSourceModel(self.data_model)
        self.proxy_model.setFilterKeyColumn(2)
        self.proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        # Table view
        self.table_view = QTableView()
        self.table_view.setModel(self.proxy_model)
        self.table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_view.setColumnWidth(0, 300)
        self.table_view.horizontalHeader().setStretchLastSection(True)
        self.table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_view.setAutoScroll(False)
        self.table_view.setSortingEnabled(True)
        # Abstract text box
        self.abstract_text = QTextEdit()
        self.abstract_text.setMaximumHeight(150)
        # Buttons
        self.add_button = QPushButton("Add layer")
        self.close_button = QPushButton("Close")

        # Connect to methods
        self.search_edit.textChanged.connect(self.filter_layers)
        self.add_button.clicked.connect(self.add_layer)
        self.close_button.clicked.connect(self.reject)
        self.table_view.selectionModel().selectionChanged.connect(self.on_selection)

        # Set layout
        first_row = QHBoxLayout()
        first_row.addWidget(QLabel("Search:"))
        first_row.addWidget(self.search_edit)

        third_row = QHBoxLayout()
        third_row.addStretch()
        third_row.addWidget(self.add_button)

        fourth_row = QHBoxLayout()
        fourth_row.addStretch()
        fourth_row.addWidget(self.close_button)

        column = QVBoxLayout()
        column.addLayout(first_row)
        column.addWidget(self.table_view)
        column.addWidget(self.abstract_text)
        column.addLayout(third_row)
        column.addLayout(fourth_row)
        self.load_services()
        # Gotta set titles and hide after adding the data, not before it:
        self.data_model.setHeaderData(0, Qt.Orientation.Horizontal, "Service")
        self.data_model.setHeaderData(1, Qt.Orientation.Horizontal, "Layer name")
        self.data_model.horizontalHeaderItem(0).setTextAlignment(Qt.AlignmentFlag.AlignLeft)
        self.data_model.horizontalHeaderItem(1).setTextAlignment(Qt.AlignmentFlag.AlignLeft)
        self.table_view.hideColumn(2)
        self.setLayout(column)
        self.setMinimumWidth(500)
        self.setMinimumHeight(500)
        self.add_button.setEnabled(False)

    def add_layer(self):
        layer = self.table_view.selectedIndexes()[0].data(Qt.ItemDataRole.UserRole)
        if layer is None:
            return

        service = layer["service"]
        title = layer["title"]
        if service in ("wms", "wcs"):
            uri = QgsDataSourceUri()
            keys = ["crs", "format", "url", "version"]
            if service == "wms":
                keys.extend(["layers", "styles"])
            else:
                keys.append("identifier")
                uri.setParam("cache", "PreferCache")
            for key in keys:
                uri.setParam(key, layer[key])
            self.iface.addRasterLayer(
                bytes(uri.encodedUri()).decode("utf-8"), title, service
            )
        elif service == "wfs":
            uri = QgsDataSourceUri()
            for key in ("typename", "url", "version"):
                uri.setParam(key, layer[key])
            uri.setParam("srsname", layer["crs"])
            uri.setParam("pagingEnabled", "true")
            uri.setParam("restrictToRequestBBOX", "1")
            self.iface.addVectorLayer(uri.uri(), title, "WFS")
        else:
            raise ValueError(
                f"Invalid service. Should be one of [wms, wcs, wfs]. Got instead: {service}"
            )

    def filter_layers(self):
        self.table_view.selectRow(0)
        string = self.search_edit.text()
        self.proxy_model.setFilterFixedString(string)

    def add_row(self, layer):
        service = layer["service"]
        layername = layer["title"]
        item_filter = QStandardItem(f"{service} {layername}")
        service = QStandardItem(service.upper())
        service.setData(layer, Qt.ItemDataRole.UserRole)
        layername = QStandardItem(layername)
        self.data_model.appendRow([service, layername, item_filter])

    def load_services(self):
        path = get_configdir() / CACHE_FILENAME
        if not path.exists():
            fetch_metadata()

        with open(path, "r") as f:
            metadata = json.loads(f.read())

        for layer in metadata:
            self.add_row(layer)

    def on_selection(self):
        self.add_button.setEnabled(True)
        layer = self.table_view.selectedIndexes()[0].data(Qt.ItemDataRole.UserRole)
        if layer is None:
            return
        self.abstract_text.setText(
            textwrap.dedent(
                f"""
                {layer["title"]}
                
                Service type: {layer["service"]}
                
                Abstract:
                {layer["abstract"]}
                
                URL:
                {layer["url"]}
                """
            )
        )
