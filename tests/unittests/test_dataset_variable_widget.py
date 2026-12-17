from __future__ import annotations

import pytest
from qgis.PyQt.QtWidgets import QCheckBox

from imodqgis.widgets import MultipleVariablesWidget, VariablesWidget


class TestVariablesWidget:
    @pytest.fixture(autouse=True)
    def setup_widget(self) -> None:
        self.widget = VariablesWidget()
        self.names = ["var1", "var2", "var3"]

    def test_set_dataset_variable(self) -> None:
        self.widget.set_dataset_variable(self.names[0])
        text = self.widget.text()
        expected_text = "Variable: var1"

        assert text == expected_text

    def test_set_dataset_variable_empty(self) -> None:
        self.widget.set_dataset_variable(None)
        text = self.widget.text()
        expected_text = "Variable: "

        assert text == expected_text

    def test_menu_populate_actions(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)
        actions = self.widget.menu_datasets.actions()
        names = [a.text() for a in actions]

        assert len(names) == 3
        assert names == self.names

    def test_menu_check_first(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)
        self.widget.menu_datasets.check_first()

        actions = self.widget.menu_datasets.actions()
        checkboxes_checked = [action.isChecked() for action in actions]

        expected_checkboxes_checked = [True, False, False]

        assert len(actions) == 3
        assert checkboxes_checked == expected_checkboxes_checked

    def test_menu_trigger_action(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)

        # Trigger second action
        self.widget.menu_datasets.actions()[1].trigger()

        actions = self.widget.menu_datasets.actions()

        assert actions[1].isChecked()

        checkboxes_checked = [action.isChecked() for action in actions]
        expected_checkboxes_checked = [False, True, False]

        assert len(actions) == 3
        assert checkboxes_checked == expected_checkboxes_checked

    def test_menu_checkbox_exlusivity(self) -> None:
        # test if only one checkbox is checked after changing
        self.widget.menu_datasets.populate_actions(self.names)

        # Trigger first action, then trigger second action
        self.widget.menu_datasets.check_first()
        self.widget.menu_datasets.actions()[1].trigger()

        actions = self.widget.menu_datasets.actions()

        checkboxes_checked = [action.isChecked() for action in actions]
        expected_checkboxes_checked = [False, True, False]

        assert len(actions) == 3
        assert checkboxes_checked == expected_checkboxes_checked
        assert checkboxes_checked != [True, True, False]


class TestMultipleVariablesWidget:
    @pytest.fixture(autouse=True)
    def setup_widget(self) -> None:
        self.widget = MultipleVariablesWidget()
        self.names = ["var1", "var2", "var3"]

    def test_menu_populate_actions(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)

        variables = self.widget.menu_datasets.variables
        expected_variables = self.names
        checkboxes = self.widget.menu_datasets.checkboxes

        assert len(variables) == 3
        assert variables == expected_variables
        assert len(checkboxes) == 3

    def test_menu_add_checkbox(self) -> None:
        checkbox_name = "Test checkbox"

        checkbox = QCheckBox(checkbox_name)
        self.widget.menu_datasets.add_checkbox(checkbox)
        actions = self.widget.menu_datasets.actions()

        assert len(actions) == 1

    def test_menu_on_check_all(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)
        # This calls on_layer_changed
        self.widget.menu_datasets.check_all.setChecked(True)

        checkboxes_checked = [
            checkbox.isChecked() for checkbox in self.widget.menu_datasets.checkboxes
        ]

        assert all(checkboxes_checked)

    def test_checked_variables(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)
        self.widget.menu_datasets.check_first()
        checked_variables = self.widget.checked_variables()

        assert len(checked_variables) == 1
        assert checked_variables[0] == 'var1'

    def test_menu_check_first(self) -> None:
        self.widget.menu_datasets.populate_actions(self.names)
        self.widget.menu_datasets.check_first()

        checkboxes_checked = [
            checkbox.isChecked() for checkbox in self.widget.menu_datasets.checkboxes
        ]

        # First item is "Check all" box
        expected = [True, False, False]

        assert checkboxes_checked == expected

    def test_change_text(self) -> None:
        # Test for completeness' sake, because text is changed in Timeseries
        # plot.
        text = "Test text"
        self.widget.setText(text)
        assert self.widget.text() == text
