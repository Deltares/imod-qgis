# Copyright © 2026 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
"""Layered meshes as a source of the elevation profile of QGIS."""
import numpy as np
from qgis.core import (
    Qgis,
    QgsAbstractProfileGenerator,
    QgsAbstractProfileResults,
    QgsAbstractProfileSource,
    QgsCoordinateTransform,
    QgsDoubleRange,
    QgsFeedback,
    QgsGeometry,
    QgsLineString,
    QgsPoint,
    QgsPolygon,
    QgsProfileIdentifyResults,
    QgsProfilePoint,
    QgsProfileSnapResult,
)
from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QPainter


def source_id(layer_id):
    return f"layered_mesh:{layer_id}"


class LayeredResults(QgsAbstractProfileResults):
    def __init__(self, generator):
        super().__init__()
        self.mesh, self.variable = generator.mesh, generator.variable
        self.layer_id = generator.layer_id
        self.numbers = generator.numbers
        self.curve = generator.curve
        self.cut = generator.cut
        self.tops, self.bottoms, self.values = generator.data
        self.colours = generator.colours
        self.drawn = np.isfinite(self.values) & (self.tops > self.bottoms)

    def type(self):
        return "layered_mesh"

    def zRange(self):
        if not self.drawn.any():
            return QgsDoubleRange()
        return QgsDoubleRange(
            float(self.bottoms[self.drawn].min()), float(self.tops[self.drawn].max())
        )

    def distanceToHeightMap(self):
        return {}

    def sampledPoints(self):
        return []

    def renderResults(self, context):
        shown, heights = context.distanceRange(), context.elevationRange()
        visible = (
            self.drawn & (self.colours[..., 3] > 0)
            & (self.cut.end >= shown.lower()) & (self.cut.start <= shown.upper())
            & (self.tops >= heights.lower()) & (self.bottoms <= heights.upper())
        )
        rows, columns = np.nonzero(visible)
        transform = context.worldTransform()  # distance and elevation to pixels
        left = transform.m11() * self.cut.start[columns] + transform.dx()
        right = transform.m11() * self.cut.end[columns] + transform.dx()
        up = transform.m22() * self.tops[rows, columns] + transform.dy()
        down = transform.m22() * self.bottoms[rows, columns] + transform.dy()
        up, down = np.minimum(up, down), np.maximum(up, down)

        painter = context.renderContext().painter()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)  # no lines between cells
        painter.setPen(Qt.PenStyle.NoPen)
        frame = QRectF(shown.lower(), heights.lower(), shown.upper() - shown.lower(),
                       heights.upper() - heights.lower())
        painter.setClipRect(
            transform.mapRect(frame).normalized(), Qt.ClipOperation.IntersectClip
        )
        colours = self.colours[rows, columns]
        for colour in np.unique(colours, axis=0):
            same = np.flatnonzero((colours == colour).all(axis=1))
            brush = QColor(*(int(c) for c in colour))
            for x0, x1, y0, y1 in zip(
                left[same].tolist(), right[same].tolist(), up[same].tolist(), down[same].tolist()
            ):
                painter.fillRect(QRectF(x0, y0, x1 - x0, y1 - y0), brush)
        painter.restore()

    # ------------------------------------------------ tools of the panel

    def column(self, distance):
        """The piece of the line at this distance, or None."""
        i = int(np.searchsorted(self.cut.start, distance, side="right")) - 1
        if i >= 0 and distance <= self.cut.end[i]:
            return i
        return None

    def snapPoint(self, point, context):
        """Snap to the top or bottom of a cell."""
        result = QgsProfileSnapResult()
        column = self.column(point.distance())
        if column is None:
            return result
        drawn = self.drawn[:, column]
        levels = np.concatenate([self.tops[drawn, column], self.bottoms[drawn, column]])
        if len(levels):
            level = float(levels[np.argmin(np.abs(levels - point.elevation()))])
            if abs(level - point.elevation()) <= context.maximumSurfaceElevationDelta:
                result.snappedPoint = QgsProfilePoint(point.distance(), level)
        return result

    def identify(self, point, context, *_):
        if not isinstance(point, QgsProfilePoint):  # a rectangle: only its centre
            distances, elevations = point, context
            point = QgsProfilePoint(
                (distances.lower() + distances.upper()) / 2,
                (elevations.lower() + elevations.upper()) / 2,
            )
        column = self.column(point.distance())
        if column is None:
            return []
        z = point.elevation()
        inside = (
            self.drawn[:, column] & (self.tops[:, column] >= z) & (self.bottoms[:, column] <= z)
        )
        if not inside.any():
            return []
        row = int(np.argmax(inside))
        number, face = self.numbers[row], int(self.cut.face[column])
        found = {
            "distance": point.distance(), "elevation": z, "layer": number,
            "top": round(float(self.tops[row, column]), 3),
            "bottom": round(float(self.bottoms[row, column]), 3),
        }
        for variable in self.mesh.variables:
            if number in self.mesh.groups[variable]:
                value = float(self.mesh.values(variable, number)[face])
                found[variable] = float(f"{value:.6g}")
        return [QgsProfileIdentifyResults(self.mesh.layer, [found])]

    # ------------------------------------------------ export

    def cells(self):
        for row, column in zip(*np.nonzero(self.drawn)):
            yield (
                row, float(self.cut.start[column]), float(self.cut.end[column]),
                float(self.tops[row, column]), float(self.bottoms[row, column]),
                float(self.values[row, column]),
            )

    def polygon(self, start, end, top, bottom, in_3d):
        if in_3d:
            a, b = self.curve.interpolatePoint(start), self.curve.interpolatePoint(end)
            corners = [
                QgsPoint(p.x(), p.y(), z)
                for p, z in ((a, top), (b, top), (b, bottom), (a, bottom), (a, top))
            ]
        else:
            corners = [
                QgsPoint(x, z)
                for x, z in ((start, top), (end, top), (end, bottom), (start, bottom), (start, top))
            ]
        return QgsGeometry(QgsPolygon(QgsLineString(corners)))

    def asGeometries(self):
        return [self.polygon(*cell[1:5], True) for cell in self.cells()]

    def asFeatures(self, kind, feedback=None):
        features = []
        for row, start, end, top, bottom, value in self.cells():
            if feedback is not None and feedback.isCanceled():
                break
            feature = QgsAbstractProfileResults.Feature()
            feature.layerIdentifier = self.layer_id
            feature.attributes = {
                "layer": self.numbers[row], "top": top, "bottom": bottom, self.variable: value,
            }
            if kind == Qgis.ProfileExportType.DistanceVsElevationTable:
                feature.attributes = {
                    "distance": start, "distance_to": end, "elevation": top, **feature.attributes,
                }
                middle = self.curve.interpolatePoint((start + end) / 2)
                feature.geometry = QgsGeometry(QgsPoint(middle.x(), middle.y(), top))
            else:
                in_3d = kind == Qgis.ProfileExportType.Features3D
                feature.geometry = self.polygon(start, end, top, bottom, in_3d)
            features.append(feature)
        return features


class LayeredGenerator(QgsAbstractProfileGenerator):
    """Made in the main thread: reads the layer there. The rest can be done in any thread."""

    def __init__(self, mesh, request):
        super().__init__()
        self.mesh = mesh
        self.layer_id = mesh.layer.id()
        self.stop = QgsFeedback()
        self.results = None
        self.curve = request.profileCurve().curveToLine()
        transform = QgsCoordinateTransform(
            request.crs(), mesh.layer.crs(), request.transformContext()
        )
        points = list(self.curve.points())
        steps = [a.distance(b) for a, b in zip(points[:-1], points[1:])]
        if transform.isValid() and not transform.isShortCircuited():
            points = [transform.transform(p.x(), p.y()) for p in points]
        self.variable = mesh.active()[0]
        self.numbers = mesh.numbers(self.variable)
        self.style = mesh.style()
        self.cut = mesh.faces().cut(
            [(p.x(), p.y()) for p in points], np.concatenate([[0.0], np.cumsum(steps)])
        )
        self.data = mesh.along(self.variable, self.cut.face)

    def sourceId(self):
        return source_id(self.layer_id)

    def feedback(self):
        return self.stop

    def flags(self):
        return Qgis.ProfileGeneratorFlags()

    def generateProfile(self, context=None):
        values = self.data[2]
        self.colours = self.style.rgba(values.reshape(-1)).reshape(*values.shape, 4)
        if self.stop.isCanceled():
            return False
        self.results = LayeredResults(self)
        return True

    def takeResults(self):
        results, self.results = self.results, None
        return results


class LayeredSource(QgsAbstractProfileSource):
    """``wanted(mesh, request)`` says if the panel that asks has the layer switched on."""

    def __init__(self, mesh, wanted, failed):
        super().__init__()
        self.mesh, self.wanted, self.failed = mesh, wanted, failed

    # QGIS 4 shows a source by its name in the list of the panel, with its own check box
    def profileSourceId(self):
        return source_id(self.mesh.layer.id())

    def profileSourceName(self):
        return f"{self.mesh.layer.name()} (layers)"

    def createProfileGenerator(self, request):
        try:
            if request.profileCurve() is None or not self.wanted(self.mesh, request):
                return None
            return LayeredGenerator(self.mesh, request)
        except Exception as error:  # an error here would stop QGIS
            self.failed(self.mesh, error)
            return None
