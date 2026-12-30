# Copyright © 2026 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
"""Connects the layered meshes of the project with the elevation profile panels of QGIS."""
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsLayoutItemElevationProfile,
    QgsMessageLog,
    QgsProject,
)
from qgis.gui import QgsElevationProfileCanvas
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QObject, QTimer
from qgis.PyQt.QtWidgets import QAction, QApplication, QComboBox, QToolBar, QTreeView

from imodqgis.elevation_profile.mesh import LayeredMesh
from imodqgis.elevation_profile.profile import LayeredSource

COMBO = "imod_profile_variable"


class Panel:
    """An elevation profile panel of QGIS, with our list of variables in its toolbar."""

    def __init__(self, canvas, changed, choose):
        self.canvas = canvas
        self.drawn = None  # the meshes, variables and colours in the last drawing
        self.combo = QComboBox()
        self.combo.setObjectName(COMBO)
        self.combo.setToolTip("Variable of the layered model, in the profile and on the map")
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.combo.activated.connect(lambda _: choose(self))
        widget = canvas
        while widget.parentWidget() is not None and not widget.findChildren(QToolBar):
            widget = widget.parentWidget()
        self.toolbar = widget.findChildren(QToolBar)[0]
        self.action = self.toolbar.addWidget(self.combo)
        # QGIS does not draw our part again if a check box changes
        self.changed = changed
        self.models = [tree.model() for tree in widget.findChildren(QTreeView) if tree.model()]
        for model in self.models:
            model.dataChanged.connect(changed)

    def alive(self):
        return not sip.isdeleted(self.canvas) and not sip.isdeleted(self.combo)

    def show_variables(self, meshes):
        names = sorted({variable for mesh in meshes for variable in mesh.variables})
        if names != [self.combo.itemText(i) for i in range(self.combo.count())]:
            self.combo.clear()
            self.combo.addItems(names)
        if meshes:
            self.combo.setCurrentText(meshes[0].active()[0])
        self.action.setVisible(bool(names))

    def draw(self, state):
        if state != self.drawn and self.canvas.profileCurve() is not None:
            self.drawn = state
            self.canvas.refresh()

    def remove(self):
        for model in self.models:
            if not sip.isdeleted(model):
                model.dataChanged.disconnect(self.changed)
        self.toolbar.removeAction(self.action)
        self.combo.setObjectName("")
        self.action.deleteLater()  # with the combo box
        self.canvas.refresh()


class ElevationProfileManager(QObject):
    def __init__(self, iface):
        super().__init__()
        self.iface = iface
        self.sources = {}  # layer id: source
        self.panels = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.update)

    # ------------------------------------------------ start and stop

    def start(self):
        project = QgsProject.instance()
        project.layersAdded.connect(self.add_layers)
        project.layersWillBeRemoved.connect(self.remove_layers)
        self.add_layers(project.mapLayers().values())

    def stop(self):
        project = QgsProject.instance()
        project.layersAdded.disconnect(self.add_layers)
        project.layersWillBeRemoved.disconnect(self.remove_layers)
        self.remove_layers(list(self.sources))
        self.timer.stop()
        for panel in self.panels:
            if panel.alive():
                panel.remove()
        self.panels = []

    def open_profile(self):
        """Open a new elevation profile panel of QGIS."""
        action = self.iface.mainWindow().findChild(QAction, "mActionElevationProfile")
        if action is not None:
            action.trigger()
        self.timer.start()

    # ------------------------------------------------ layers

    def add_layers(self, layers):
        for layer in layers:
            if layer.type() != Qgis.LayerType.Mesh or not layer.isValid():
                continue
            mesh = LayeredMesh(layer)
            if not mesh.variables or layer.id() in self.sources:
                continue
            self.hide_surface(layer)
            source = LayeredSource(mesh, self.wanted, self.failed)
            self.sources[layer.id()] = source
            QgsApplication.profileSourceRegistry().registerProfileSource(source)
            layer.rendererChanged.connect(self.something_changed)
            layer.activeScalarDatasetGroupChanged.connect(self.something_changed)
            layer.dataChanged.connect(mesh.clear)
        self.timer.start()

    def remove_layers(self, ids):
        for layer_id in ids:
            source = self.sources.pop(layer_id, None)
            if source is not None:
                layer = source.mesh.layer
                layer.rendererChanged.disconnect(self.something_changed)
                layer.activeScalarDatasetGroupChanged.disconnect(self.something_changed)
                layer.dataChanged.disconnect(source.mesh.clear)
                registry = QgsApplication.profileSourceRegistry()
                if hasattr(registry, "findSourceById"):  # QGIS 4
                    registry.unregisterProfileSource(source.profileSourceId())
                else:
                    registry.unregisterProfileSource(source)

    @staticmethod
    def hide_surface(layer):
        """QGIS draws the mesh itself as a line at 0 m: no meaning for a layered mesh."""
        properties = layer.elevationProperties()
        symbol = properties.profileLineSymbol()
        if symbol is not None and symbol.opacity() > 0:
            symbol = symbol.clone()
            symbol.setOpacity(0)
            properties.setProfileLineSymbol(symbol)

    def something_changed(self, *_):
        self.timer.start()

    def failed(self, mesh, error):
        QgsMessageLog.logMessage(
            f"{mesh.layer.name()}: {type(error).__name__}: {error}", "iMOD",
            Qgis.MessageLevel.Warning,
        )

    # ------------------------------------------------ panels

    def canvases(self):
        return [w for w in QApplication.allWidgets() if isinstance(w, QgsElevationProfileCanvas)]

    def wanted(self, mesh, request):
        """Whether the layer is switched on in the panel or layout item with this line."""
        self.timer.start()  # a new panel may need its list of variables
        if hasattr(QgsElevationProfileCanvas, "sources"):
            return True  # QGIS 4 only asks the sources that are switched on
        line = request.profileCurve()
        owners = self.canvases()
        for layout in QgsProject.instance().layoutManager().printLayouts():
            owners += [i for i in layout.items() if isinstance(i, QgsLayoutItemElevationProfile)]
        owners = [
            o for o in owners if o.profileCurve() is not None and o.profileCurve().equals(line)
        ]
        layer_id = mesh.layer.id()
        return not owners or any(layer_id in [l.id() for l in o.layers()] for o in owners)

    def meshes(self, canvas):
        """The layered meshes that are switched on in a panel."""
        if hasattr(canvas, "sources"):  # QGIS 4
            shown = {source.profileSourceId() for source in canvas.sources() if source}
            return [s.mesh for s in self.sources.values() if s.profileSourceId() in shown]
        shown = {layer.id() for layer in canvas.layers()}
        return [s.mesh for layer_id, s in self.sources.items() if layer_id in shown]

    def update(self):
        """After a change: draw again what is different."""
        self.panels = [panel for panel in self.panels if panel.alive()]
        known = [panel.canvas for panel in self.panels]
        for canvas in self.canvases():
            if canvas not in known and canvas.window().findChildren(QToolBar):
                self.panels.append(Panel(canvas, self.something_changed, self.choose))
        for panel in self.panels:
            meshes = self.meshes(panel.canvas)
            panel.show_variables(meshes)
            panel.draw([(m.layer.id(), m.active()[0], m.style().key) for m in meshes])

    def choose(self, panel):
        for mesh in self.meshes(panel.canvas):
            mesh.set_variable(panel.combo.currentText())
