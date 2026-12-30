# Copyright © 2026 Deltares
# SPDX-License-Identifier: GPL-2.0-or-later
#
"""Cut a line through a mesh. Only numpy: no QGIS here."""
import re
from dataclasses import dataclass

import numpy as np

NAME = re.compile(r"^(.+)_layer_(\d+)$")


def layered_groups(names):
    """{variable: {layer number: group index}} from the names {group index: name}."""
    groups = {}
    for index, name in names.items():
        match = NAME.match(name.strip())
        if match:
            groups.setdefault(match[1], {})[int(match[2])] = index
    return groups


def variables(groups):
    """Variables that can be drawn: those that have a top and a bottom for their layers."""
    limits = set(groups.get("top", {})) & set(groups.get("bottom", {}))
    return sorted(v for v in groups if v not in ("top", "bottom") and limits & set(groups[v]))


@dataclass
class Cut:
    """Pieces of the line, each inside one face; sorted by distance."""

    face: np.ndarray
    start: np.ndarray
    end: np.ndarray


class Faces:
    """Convex faces, as an array of corner coordinates (faces, corners, 2)."""

    def __init__(self, x, y, faces):
        width = max((len(f) for f in faces), default=3)
        # shorter faces repeat their last corner
        nodes = np.array([list(f) + [f[-1]] * (width - len(f)) for f in faces], dtype=int)
        self.corners = np.stack([np.asarray(x)[nodes], np.asarray(y)[nodes]], axis=-1)
        self.low, self.high = self.corners.min(axis=1), self.corners.max(axis=1)
        following = np.roll(self.corners, -1, axis=1)
        area = np.sum(
            self.corners[..., 0] * following[..., 1] - following[..., 0] * self.corners[..., 1],
            axis=1,
        )
        edges = following - self.corners
        sign = np.where(area < 0, -1.0, 1.0)[:, None]
        # normals that point outwards
        self.normals = np.stack([edges[..., 1] * sign, -edges[..., 0] * sign], axis=-1)

    def cut_segment(self, p, q):
        """Faces along the segment p-q, and the parts (0-1) of the segment inside them."""
        low, high = np.minimum(p, q), np.maximum(p, q)
        near = np.flatnonzero(np.all((self.low <= high) & (self.high >= low), axis=1))
        normals = self.normals[near]
        outside = np.einsum("fcd,fcd->fc", normals, p - self.corners[near])  # > 0: p outside
        speed = normals @ (q - p)  # > 0: leaving the face
        scale = np.abs(normals).sum(axis=-1) * 1e-9 * max(1.0, float(np.abs(q - p).max()))
        parallel = np.abs(speed) <= scale
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -outside / speed
        start = np.where(~parallel & (speed < 0), t, 0.0).max(axis=1).clip(0, 1)
        end = np.where(~parallel & (speed > 0), t, 1.0).min(axis=1).clip(0, 1)
        missed = (parallel & (outside > scale)).any(axis=1)
        inside = ~missed & (end - start > 1e-12)
        return near[inside], start[inside], end[inside]

    def cut(self, points, distances):
        """Cut along a line; ``distances`` along the line belong to its ``points``."""
        points, distances = np.asarray(points, dtype=float), np.asarray(distances, dtype=float)
        parts = [(np.empty(0, dtype=int), np.empty(0), np.empty(0))]
        for i in range(len(points) - 1):
            length = distances[i + 1] - distances[i]
            if length <= 0:
                continue
            face, start, end = self.cut_segment(points[i], points[i + 1])
            order = np.lexsort((face, start))
            face, start, end = face[order], start[order], end[order]
            # A line along an edge is in both faces: keep one
            keep = np.ones(len(face), dtype=bool)
            middle = (start + end) / 2
            keep[1:] = np.diff(middle) > 1e-9
            parts.append(
                (face[keep], distances[i] + start[keep] * length, distances[i] + end[keep] * length)
            )
        return Cut(*(np.concatenate(values) for values in zip(*parts)))
