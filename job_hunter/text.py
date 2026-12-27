"""Text helper shared by the filter, the matching and the privacy step."""

import unicodedata

LETTERS = {"ł": "l", "Ł": "l", "ø": "o", "Ø": "o"}


def fold(text: str) -> str:
    """Lowercase and remove accents, keeping exactly one character for each one of `text`.

    The positions stay the same, so a match in the folded text can be cut from the original.
    """
    return "".join(_fold_character(character) for character in text)


def _fold_character(character: str) -> str:
    # These letters have no accent to remove
    character = LETTERS.get(character, character)
    base = unicodedata.normalize("NFD", character)[0].lower()
    return base if len(base) == 1 else character
