from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real


def is_finite_number(value: object) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and (isinstance(value, int) or math.isfinite(value))
    )


@dataclass(frozen=True, slots=True)
class NumericSetting:
    default: int | float
    minimum: int | float
    maximum: int | float
    step: int | float
    decimals: int = 2
    suffix: str = ""

    def contains(self, value: object) -> bool:
        correct_type = type(value) is int if type(self.default) is int else is_finite_number(value)
        return correct_type and self.minimum <= value <= self.maximum


RENDER_NUMERIC = {
    "columns": NumericSetting(120, 1, 1000, 5, 0),
    "brightness": NumericSetting(0.0, -1.0, 1.0, 0.05),
    "contrast": NumericSetting(1.1, 0.05, 5.0, 0.05),
    "gamma": NumericSetting(1.0, 0.1, 5.0, 0.05),
    "smoothing": NumericSetting(0.0, 0.0, 1.0, 0.05),
    "local_contrast": NumericSetting(0.0, 0.0, 1.0, 0.05),
    "sharpness": NumericSetting(0.2, 0.0, 3.0, 0.05),
    "cutoff": NumericSetting(1.0, 0.0, 20.0, 0.5, 2, " %"),
    "dither_strength": NumericSetting(0.75, 0.0, 2.0, 0.05),
    "edge_strength": NumericSetting(1.4, 0.0, 5.0, 0.05),
    "edge_threshold": NumericSetting(0.12, 0.001, 1.0, 0.01, 3),
}
POSTERIZE_LEVELS = (0, *range(2, 17))
FONT_SIZE = NumericSetting(11, 6, 32, 1, 0, " pt")
DEFAULT_FONT_PRESET = "monospace"
DEFAULT_GRID_VISIBLE = True
