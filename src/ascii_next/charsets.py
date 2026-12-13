from __future__ import annotations


def _braille_charset() -> str:
    """Return all Braille patterns, ordered by dot count and then codepoint."""
    characters = (chr(codepoint) for codepoint in range(0x2800, 0x2900))
    return "".join(
        sorted(
            characters,
            key=lambda character: ((ord(character) - 0x2800).bit_count(), ord(character)),
        )
    )


CHARSET_PRESETS: dict[str, tuple[str, str]] = {
    "ascii_classic": ("ASCII — классика", " .:-=+*#%@"),
    "ascii_detailed": ("ASCII — детально", " .,:;irsXA253hMHGS#9B&@"),
    "blocks": ("Блоки", " ░▒▓█"),
    "braille": ("Брайль — 256", _braille_charset()),
}
DEFAULT_CHARSET = CHARSET_PRESETS["ascii_detailed"][1]


def charset_preset_key(charset: str) -> str | None:
    return next(
        (key for key, (_, candidate) in CHARSET_PRESETS.items() if candidate == charset),
        None,
    )
