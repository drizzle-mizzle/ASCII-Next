from __future__ import annotations

import json
from dataclasses import replace

import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QFontDatabase, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from tests.support import configure_test_settings, wait_for_result

from ascii_next.editor_settings import EditorSettings
from ascii_next.main_window import MainWindow
from ascii_next.models import RenderSettings
from ascii_next.preset_store import PresetStore
from ascii_next.setting_specs import RENDER_NUMERIC


@pytest.mark.parametrize("name", RENDER_NUMERIC)
def test_numeric_bounds_round_trip_and_reset(app, tmp_path, name) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    panel = window.settings_panel
    try:
        spec = RENDER_NUMERIC[name]
        for value in (spec.minimum, spec.maximum):
            settings = replace(RenderSettings(), **{name: value})
            saved = replace(panel.editor_settings(), render=settings)
            saved = EditorSettings.from_dict(saved.to_dict())
            panel.apply_editor_settings(saved, None)
            assert panel.settings() == settings
            button = panel._fields[name][1]
            assert button.isEnabled() == (value != spec.default)
            if button.isEnabled():
                button.click()
            assert getattr(panel.settings(), name) == spec.default
        for invalid in (False, float("nan"), float("inf"), "123", spec.maximum + spec.step):
            with pytest.raises(ValueError):
                replace(RenderSettings(), **{name: invalid}).validate()
    finally:
        window.close()
        app.processEvents()


def test_each_field_has_an_accessible_reset_with_one_logical_change(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    panel = window.settings_panel
    try:
        baseline = panel.editor_settings()
        another_family = next(
            (name for name in QFontDatabase.families() if name != baseline.font_family), None
        )
        changes = {
            "algorithm": "structural",
            "resampling": "nearest",
            "dither_method": "ordered",
            "posterize_levels": 4,
            "charset": " x",
            "charset_preset": "blocks",
            "font_preset": "arial",
            "font_family": another_family,
            "font_size": 24,
        }
        assert all(
            panel._fields[key][1] is None for key in ("grid_visible", "autocontrast", "invert")
        )
        edits = []
        panel.settingsChanged.connect(lambda: edits.append(panel.settings()))
        for name, value in changes.items():
            widget, button, _, _ = panel._fields[name]
            if value is not None:
                panel._set_value(name, value)
                assert button.isEnabled()
            assert button.accessibleName() and button.toolTip()
            assert button.focusPolicy() == Qt.FocusPolicy.StrongFocus
            assert button.width() == button.height() == 26
            before = len(edits)
            if value is not None:
                button.click()
            assert len(edits) - before <= 1
            assert panel._value(name) == panel._base_values()[name]
            assert widget.accessibleName()
            panel.apply_editor_settings(baseline, "universal")
    finally:
        window.close()
        app.processEvents()


def test_wheel_over_value_controls_scrolls_the_panel(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    panel = window.settings_panel
    window.show()
    app.processEvents()
    scroll = window.main_splitter.widget(0)
    bar = scroll.verticalScrollBar()
    try:
        controls = [
            panel.columns_field.slider,
            panel.columns_field.spin_box,
            panel.font_size,
            panel.algorithm_combo,
            panel.font_combo,
        ]
        assert bar.maximum() > 0
        for widget in controls:
            bar.setValue(0)
            widget.setFocus()
            bar.setValue(0)
            previous = panel.editor_settings()
            local = widget.rect().center()
            event = QWheelEvent(
                QPointF(local),
                QPointF(widget.mapToGlobal(local)),
                QPoint(),
                QPoint(0, -120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            QApplication.sendEvent(widget, event)
            assert panel.editor_settings() == previous
            assert bar.value() > 0
        QTest.keyClick(panel.font_size, Qt.Key.Key_Up)
        assert panel.font_size.value() == 10
    finally:
        window.close()
        app.processEvents()


def test_reset_all_restores_the_left_panel_in_one_update(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    panel = window.settings_panel
    try:
        defaults = panel.editor_settings()
        panel.columns_field.spin_box.setValue(186)
        panel.font_size.setValue(19)
        panel.grid_checkbox.setChecked(not defaults.grid_visible)
        panel.charset_edit.setText(" .x@")
        changes = []
        panel.settingsChanged.connect(lambda: changes.append(panel.editor_settings()))
        panel.reset_button.click()
        assert panel.preset_key == "universal"
        assert changes == [defaults]
    finally:
        window.close()
        app.processEvents()


def test_named_presets_confirm_persist_and_apply_in_one_render(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    QSettings().setValue("remember_settings", False)
    texts = []
    questions = []
    answers = []
    warnings = []
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: texts.pop(0))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[-1]))

    def confirm(*args):
        questions.append(args[2])
        return answers.pop(0)

    monkeypatch.setattr(QMessageBox, "question", confirm)
    window = MainWindow()
    panel = window.settings_panel
    try:
        assert not panel.delete_preset_button.isEnabled()
        panel.columns_field.spin_box.setValue(185)
        panel.font_size.setValue(19)
        panel.grid_checkbox.setChecked(False)
        panel.charset_edit.setText(" .x@")
        original = panel.editor_settings()
        texts.extend([("Draft", False), ("   ", True), ("Universal", True), ("  Evening  ", True)])
        for _ in range(4):
            panel.save_preset_button.click()
        assert len(warnings) == 2
        assert panel.preset_combo.currentText() == "Evening"
        assert panel.delete_preset_button.isEnabled()
        panel.columns_field.spin_box.setValue(193)
        assert panel.preset_combo.currentText() == "Evening *"
        texts.extend([("EVENING", True), ("Evening", True)])
        answers.extend([QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes])
        panel.save_preset_button.click()
        assert panel.preset_combo.currentText() == "Evening *"
        panel.save_preset_button.click()
        saved = replace(original, render=replace(original.render, columns=193))
        assert panel.editor_settings() == saved
    finally:
        window.close()
        app.processEvents()

    restored = MainWindow()
    panel = restored.settings_panel
    try:
        wait_for_result(app, restored)
        assert panel.settings().columns == 120
        edits = []
        panel.settingsChanged.connect(lambda: edits.append(panel.editor_settings()))
        panel.preset_combo.setCurrentIndex(panel.preset_combo.findData("user:evening"))
        wait_for_result(app, restored)
        assert edits == [saved]
        assert restored._result.art.columns == 193
        answers.extend([QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes])
        panel.delete_preset_button.click()
        assert panel.delete_preset_button.isEnabled()
        panel.delete_preset_button.click()
        assert panel.preset_combo.findData("user:evening") == -1
        assert all("Evening" in question for question in questions)
        store = PresetStore(QSettings())
        assert store.invalid_count == 0
        assert store.entries == {}
    finally:
        restored.close()
        app.processEvents()


def test_corrupt_presets_are_skipped_and_future_fields_survive_updates(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    settings = QSettings()
    key = "editor_presets"
    settings.setValue(key, "{bad json")
    assert PresetStore(settings).invalid_count == 1
    source = EditorSettings().to_dict()
    source["render"]["future_option"] = 42
    settings.setValue(
        key,
        json.dumps(
            {
                "version": 1,
                "future_root": "keep",
                "presets": [
                    {"name": "Good", "settings": source, "future_entry": True},
                    {"name": "Broken", "settings": {"render": {"columns": False}}},
                ],
            }
        ),
    )
    store = PresetStore(settings)
    assert store.invalid_count == 1
    assert list(store.entries) == ["user:good"]
    store.save("GOOD", EditorSettings(), overwrite=True)
    saved = json.loads(settings.value(key))
    assert saved["future_root"] == "keep"
    assert saved["presets"][0]["future_entry"] is True
    assert saved["presets"][0]["settings"]["render"]["future_option"] == 42
    settings.setValue(key, '{"version": 2, "presets": []}')
    assert PresetStore(settings).read_only
