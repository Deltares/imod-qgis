# Copyright © 2021 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Import the code for the DockWidget
from pathlib import Path

from qgis import core
from qgis.gui import QgsDockWidget
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from imodqgis.dependencies import pyqtgraph_0_14_0 as pg
from imodqgis.widgets import ImodDockWidget

# Set plot background color
pg.setConfigOption("background", "w")
pg.setConfigOption("foreground", "k")
pg.setConfigOption("antialias", True)


class ImodPlugin:
    def __init__(self, iface):
        # Save reference to the QGIS interface
        self.iface = iface
        self.timeseries_widget = None
        self.cross_section_widget = None
        self.action_timeseries = None
        self.action_cross_section = None
        self.netcdf_manager = None
        self.elevation_profile = None
        self.plugin_dir = Path(__file__).parent
        self.pluginIsActive = False
        self.toolbar = iface.addToolBar("iMOD")
        self.toolbar.setObjectName("iMOD")

    def add_action(self, icon_name, text="", callback=None, add_to_toolbar=False):
        icon = QIcon(str(self.plugin_dir / "icons" / icon_name))
        action = QAction(icon, text, self.iface.mainWindow())
        action.triggered.connect(callback)
        if add_to_toolbar:
            self.toolbar.addAction(action)
        return action

    def initGui(self):
        self.action_about_dialog = self.add_action(
            "iMOD.svg", "About", self.about_dialog, True
        )

        self.action_ipf_dialog = self.add_action(
            "ipf-reader.svg", "Open IPF", self.ipf_dialog, True
        )
        self.action_gef_dialog = self.add_action(
            "gef-reader.svg", "Open GEF", self.gef_dialog, True
        )
        self.action_idf_dialog = self.add_action(
            "idf-conversion.svg", "Open IDF", self.idf_dialog, True
        )
        self.action_timeseries = self.add_action(
            "time-series.svg", "Time Series", self.toggle_timeseries, True
        )
        self.action_cross_section = self.add_action(
            "cross-section.svg", "Cross section", self.toggle_cross_section, True
        )
        # Plugins can add to the QGIS elevation profile since QGIS 3.38
        if hasattr(core, "QgsProfileSourceRegistry"):
            from imodqgis.elevation_profile import ElevationProfileManager

            self.elevation_profile = ElevationProfileManager(self.iface)
            self.elevation_profile.start()
            self.action_elevation_profile = self.add_action(
                "elevation-profile.svg",
                "Elevation profile with layers",
                self.elevation_profile.open_profile,
                True,
            )
        # self.action_netcdf_manager = self.add_action(
        #    "iMOD.svg", "NetCDF Manager", self.toggle_netcdf_manager, False
        # )
        self.action_nhi_data = self.add_action(
            "NHI-portal.svg", "Add NHI Data", self.nhi_data_dialog, True
        )

    def about_dialog(self):
        from imodqgis.about import ImodAboutDialog

        dialog = ImodAboutDialog(self.iface)
        dialog.show()
        dialog.exec()

    def gef_dialog(self):
        from imodqgis.gef import ImodGefDialog

        dialog = ImodGefDialog()
        dialog.show()
        dialog.exec()

    def ipf_dialog(self):
        from imodqgis.ipf import ImodIpfDialog

        dialog = ImodIpfDialog()
        dialog.show()
        dialog.exec()
        
    def idf_dialog(self):
        from imodqgis.idf import ImodIdfDialog

        dialog = ImodIdfDialog(self.iface)
        dialog.show()
        dialog.exec()

    def nhi_data_dialog(self):
        from imodqgis.nhi_data import ImodNhiDataDialog

        dialog = ImodNhiDataDialog(self.iface)
        dialog.show()
        dialog.exec()

    # Note, normally one would be able to simply hide a widget, and make it
    # visible again. However, due to a Qt Bug:
    # https://bugreports.qt.io/browse/QTBUG-69922
    # This will break the docking behavior. To avoid this, currently toggling
    # simply fully reinitializes the widget.

    def toggle_timeseries(self):
        from imodqgis.timeseries import ImodTimeSeriesWidget

        self.timeseries_widget = ImodDockWidget("iMOD Time Series Plot")
        self.timeseries_widget.setObjectName("ImodTimeSeriesDock")
        self.iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.timeseries_widget)
        widget = ImodTimeSeriesWidget(self.timeseries_widget, self.iface)
        self.timeseries_widget.setWidget(widget)

    def toggle_cross_section(self):
        from imodqgis.cross_section import ImodCrossSectionWidget

        self.cross_section_widget = ImodDockWidget("iMOD Cross Section Plot")
        self.cross_section_widget.setObjectName("ImodCrossSectionDock")
        self.iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.cross_section_widget)
        widget = ImodCrossSectionWidget(self.cross_section_widget, self.iface)
        self.cross_section_widget.setWidget(widget)

    def toggle_netcdf_manager(self):
        from imodqgis.netcdf_manager import ImodNetcdfManagerWidget

        self.netcdf_manager = QgsDockWidget("iMOD NetCDF Manager")
        self.netcdf_manager.setObjectName("ImodNetcdfDock")
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.netcdf_manager)
        widget = ImodNetcdfManagerWidget(self.netcdf_manager)
        self.netcdf_manager.setWidget(widget)

    def _import_all_submodules(self):
        """
        Import all submodules, required for test bench
        """
        from imodqgis import cross_section, ipf, nhi_data, timeseries, utils, widgets  # noqa

    def unload(self):
        if self.elevation_profile is not None:
            self.elevation_profile.stop()
            self.elevation_profile = None
        del self.toolbar
        # self.toolbar.deleteLater()
