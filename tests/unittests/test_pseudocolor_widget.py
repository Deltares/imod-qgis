from __future__ import annotations

from typing import Iterator

import numpy as np
import pytest

from imodqgis.widgets.pseudocolor_widget import ImodPseudoColorWidget


@pytest.fixture
def pseudocolor_widget(qgis_app: object) -> Iterator[ImodPseudoColorWidget]:
    widget = ImodPseudoColorWidget()
    widget.set_data(np.linspace(0.0, 10.0, 11))
    try:
        yield widget
    finally:
        widget.close()


@pytest.mark.parametrize("checked", [True, False])
def test_shader_clip_follows_checkbox(
    pseudocolor_widget: ImodPseudoColorWidget, checked: bool
) -> None:
    pseudocolor_widget.clip_checkbox.setChecked(checked)

    shader = pseudocolor_widget.shader()

    assert shader.clip() is checked
