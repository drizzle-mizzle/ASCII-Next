from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QObject, QThreadPool, Signal


class WorkerResults(QObject):
    finished = Signal(object)


def background_pool(name: str) -> QThreadPool:
    # The pool and its signals must outlive a window while native calls finish.
    application = QCoreApplication.instance()
    pool = application.findChild(QThreadPool, name)
    if pool is None:
        pool = QThreadPool(application)
        pool.setObjectName(name)
        pool.setMaxThreadCount(1)
        WorkerResults(pool)
    return pool


def worker_results(pool: QThreadPool) -> WorkerResults:
    return pool.findChild(WorkerResults)
