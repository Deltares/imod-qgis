# Copyright © 2026 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
"""A layered mesh layer of QGIS: its geometry, values and colours."""
import numpy as np
from qgis.core import QgsColorRampShader, QgsMesh, QgsMeshDatasetIndex

from imodqgis.elevation_profile.section import Faces, layered_groups, variables


class Style:
    """Colours of a variable, copied: safe to use outside the main thread."""

    def __init__(self, shader, opacity):
        self.shader = QgsColorRampShader(shader)
        self.opacity = opacity
        items = self.shader.colorRampItemList()
        self.key = (
            int(self.shader.colorRampType()), self.shader.clip(), opacity,
            self.shader.minimumValue(), self.shader.maximumValue(),
            tuple((item.value, item.color.rgba()) for item in items),
        )

    def rgba(self, values):
        """Colour of each value, as (n, 4) integers; alpha 0 for values without a colour."""
        unique, inverse = np.unique(np.asarray(values, dtype=float), return_inverse=True)
        colours = np.zeros((len(unique), 4), dtype=int)
        for i, value in enumerate(unique):
            if np.isfinite(value):
                ok, *colour = self.shader.shade(float(value))
                if ok:
                    colours[i] = colour
        colours[:, 3] = np.round(colours[:, 3] * self.opacity)
        return colours[inverse.reshape(-1)]


class LayeredMesh:
    def __init__(self, layer):
        self.layer = layer
        self.names = {
            index: layer.datasetGroupMetadata(QgsMeshDatasetIndex(index, 0)).name()
            for index in layer.datasetGroupsIndexes()
        }
        self.groups = layered_groups(self.names)
        self.variables = variables(self.groups)
        self._faces = None
        self._values = {}

    def clear(self):
        self._faces = None
        self._values = {}

    # ------------------------------------------------ what the layer shows

    def active(self):
        """(variable, layer number) of the map; another group gives the first variable."""
        index = self.layer.rendererSettings().activeScalarDatasetGroup()
        for variable in self.variables:
            for number, group in self.groups[variable].items():
                if group == index:
                    return variable, number
        return self.variables[0], min(self.groups[self.variables[0]])

    def set_variable(self, variable):
        """Show another variable of the same layer number, on the map as well."""
        current, number = self.active()
        if variable not in self.variables or variable == current:
            return
        numbers = self.groups[variable]
        settings = self.layer.rendererSettings()
        settings.setActiveScalarDatasetGroup(numbers.get(number, numbers[min(numbers)]))
        self.layer.setRendererSettings(settings)
        self.layer.triggerRepaint()
        self.layer.emitStyleChanged()

    def style(self):
        variable, number = self.active()
        settings = self.layer.rendererSettings()
        scalar = settings.scalarSettings(self.groups[variable][number])
        return Style(scalar.colorRampShader(), scalar.opacity() * self.layer.opacity())

    # ------------------------------------------------ data

    def numbers(self, variable):
        """Layer numbers that have a top, a bottom and this variable."""
        return sorted(
            set(self.groups[variable]) & set(self.groups["top"]) & set(self.groups["bottom"])
        )

    def faces(self):
        if self._faces is None:
            mesh = QgsMesh()
            self.layer.dataProvider().populateMesh(mesh)
            vertices = [mesh.vertex(i) for i in range(mesh.vertexCount())]
            self._faces = Faces(
                [v.x() for v in vertices], [v.y() for v in vertices],
                [mesh.face(i) for i in range(mesh.faceCount())],
            )
        return self._faces

    def dataset(self, group):
        """The time step of the map, for data with time."""
        shown = max(self.layer.staticScalarDatasetIndex().dataset(), 0)
        return QgsMeshDatasetIndex(group, min(shown, self.layer.datasetCount(
            QgsMeshDatasetIndex(group, 0)) - 1))

    def values(self, variable, number):
        """Values of all faces."""
        index = self.dataset(self.groups[variable][number])
        key = (index.group(), index.dataset())
        if key not in self._values:
            count = len(self.faces().corners)
            block = self.layer.dataProvider().datasetValues(index, 0, count)
            values = np.array(block.values(), dtype=np.float32)
            if len(values) != count:
                raise ValueError(f"{self.names[key[0]]}: the values are not on the faces")
            self._values[key] = values
        return self._values[key]

    def along(self, variable, faces):
        """(tops, bottoms, values) as arrays (layers, faces)."""
        numbers = self.numbers(variable)
        return tuple(
            np.array([self.values(name, number)[faces] for number in numbers], dtype=float)
            for name in ("top", "bottom", variable)
        )


