"""Time the same application and window as normal launches with isolated settings."""

import json
from pathlib import Path
from time import perf_counter_ns

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer

from ascii_next.app import create_application


def measure(report: Path, entered: int) -> int:
    application = create_application()
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(report.parent))
    application.setOrganizationName("ASCII-Next-Benchmark")
    application.setApplicationName("ASCII-Next-Benchmark")

    from ascii_next.main_window import MainWindow

    times = {"launcher": entered, "imports": perf_counter_ns()}
    window = MainWindow()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)

    class PaintProbe(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.Paint:
                times.setdefault("paint", perf_counter_ns())
                if window._result is not None and "preview" not in times:
                    times["preview"] = perf_counter_ns()
                    QTimer.singleShot(0, application.quit)
            return False

    probe = PaintProbe()
    window.ascii_view.viewport().installEventFilter(probe)
    window.show()
    QTimer.singleShot(15000, application.quit)
    application.exec()
    if "preview" not in times:
        return 1

    import hashlib

    from ascii_next.engine import _native_prepare_tone

    result = window._result
    digest = hashlib.sha256(result.art.text.encode())
    digest.update(result.processed_preview.tobytes())
    report.write_text(
        json.dumps(
            {
                "times": times,
                "render_ms": result.elapsed_ms,
                "native": _native_prepare_tone is not None,
                "sha256": digest.hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    return 0
