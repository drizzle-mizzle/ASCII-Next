from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QThreadPool


def background_pool(name: str) -> QThreadPool:
    # Native calls can outlive a closed window, so the application owns the pools.
    application = QCoreApplication.instance()
    pool = application.findChild(QThreadPool, name)
    if pool is None:
        pool = QThreadPool(application)
        pool.setObjectName(name)
        pool.setMaxThreadCount(1)
    return pool
