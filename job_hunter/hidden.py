"""Gives a number to each word that the user hides, so that Gemini can use the line around it.

Gemini reads "Intern, [HIDDEN 1]". The word comes back on this computer, after the checks.
"""

import re
from collections.abc import Iterable

from job_hunter.text import fold

MARK = "[HIDDEN]"
NUMBERED = re.compile(r"\[HIDDEN (\d+)\]")


class HiddenWords:
    def __init__(self, words: Iterable[str] = ()):
        self.words = list(words)

    def show(self, text: str) -> str:
        def word(match: re.Match) -> str:
            number = int(match[1])
            return self.words[number - 1] if 0 < number <= len(self.words) else match[0]

        return NUMBERED.sub(word, text)

    def hide(self, text: str) -> str:
        """Text such as a new line of the CV can have the words again."""
        numbers = {}
        for number, word in enumerate(self.words, 1):
            numbers.setdefault(fold(word), number)
        if not numbers:
            return text
        names = "|".join(map(re.escape, sorted(numbers, key=len, reverse=True)))
        # The folded text has the same positions
        pieces, position = [], 0
        for match in re.finditer(rf"(?<!\w)(?:{names})(?!\w)", fold(text)):
            pieces += [text[position : match.start()], f"[HIDDEN {numbers[match[0]]}]"]
            position = match.end()
        return "".join(pieces) + text[position:]


def number_words(original: list[str], anonymized: str) -> tuple[str, HiddenWords]:
    """The anonymized text with a number in each mark, and the words behind the numbers.

    Both have the same lines. A line that can't be compared keeps its marks without a number, and
    is never sent.
    """
    words: list[str] = []
    result = []
    for line, hidden in zip(original, anonymized.split("\n"), strict=True):
        if MARK in hidden:
            # The other marks, such as [LINK], stay as they are
            parts = re.split(r"(\[[A-Z ]+\])", hidden)
            pattern = "".join(
                "(.+?)" if part == MARK else ".+?" if number % 2 else re.escape(part)
                for number, part in enumerate(parts)
            )
            match = re.fullmatch(pattern, line)
            for word in match.groups() if match else ():
                if word not in words:
                    words.append(word)
                hidden = hidden.replace(MARK, f"[HIDDEN {words.index(word) + 1}]", 1)
        result.append(hidden)
    return "\n".join(result), HiddenWords(words)


def lost_words(text: str, proof: str) -> list[str]:
    """The numbered words of the proof that a new line forgot, or invented."""
    return sorted(
        {m[0] for m in NUMBERED.finditer(text)} ^ {m[0] for m in NUMBERED.finditer(proof)}
    )
