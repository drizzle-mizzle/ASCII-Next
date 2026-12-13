"""Original loop from a9ee65f, kept for differential tests and benchmarks only."""

from __future__ import annotations

import numpy as np

from ascii_next.engine import CancellationCheck, _check_cancelled


def original_floyd_steinberg(
    tone: np.ndarray,
    levels: int,
    strength: float,
    cancelled: CancellationCheck | None = None,
) -> np.ndarray:
    """Serpentine Floyd–Steinberg quantization with adjustable error diffusion."""
    work = tone.astype(np.float32).copy()
    rows, columns = work.shape
    result = np.zeros((rows, columns), dtype=np.int32)
    maximum = levels - 1

    for y in range(rows):
        _check_cancelled(cancelled)
        left_to_right = y % 2 == 0
        coordinates = range(columns) if left_to_right else range(columns - 1, -1, -1)
        direction = 1 if left_to_right else -1

        for x in coordinates:
            old = float(work[y, x])
            index = int(np.rint(np.clip(old, 0.0, 1.0) * maximum))
            result[y, x] = index
            error = (old - index / maximum) * strength

            next_x = x + direction
            if 0 <= next_x < columns:
                work[y, next_x] += error * (7.0 / 16.0)

            if y + 1 < rows:
                behind = x - direction
                forward = x + direction
                if 0 <= behind < columns:
                    work[y + 1, behind] += error * (3.0 / 16.0)
                work[y + 1, x] += error * (5.0 / 16.0)
                if 0 <= forward < columns:
                    work[y + 1, forward] += error * (1.0 / 16.0)

    return result
