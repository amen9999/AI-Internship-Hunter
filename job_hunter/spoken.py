"""Translates the spoken languages of a CV and their levels, without Gemini."""

import re

from job_hunter.text import fold

FRENCH = {
    "arabic": "arabe",
    "english": "anglais",
    "french": "français",
    "german": "allemand",
    "spanish": "espagnol",
    "italian": "italien",
    "portuguese": "portugais",
    "dutch": "néerlandais",
    "turkish": "turc",
    "chinese": "chinois",
    "russian": "russe",
    "native language": "langue maternelle",
    "native": "langue maternelle",
    "fluent": "courant",
    "intermediate": "intermédiaire",
    "beginner": "débutant",
    "level": "niveau",
}
ENGLISH = {
    fold(french): english for english, french in FRENCH.items() if english != "native language"
}


def translate_language(text: str, language: str) -> str:
    """ "Arabic: Native" is "Arabe : langue maternelle" in a French CV."""
    words = FRENCH if language == "fr" else ENGLISH
    # The longest first, so that "native language" is not cut
    names = "|".join(sorted({*words, *(fr for fr in FRENCH.values())}, key=len, reverse=True))
    text = re.sub(
        rf"\b(?:{names})\b", lambda m: words.get(fold(m[0]), m[0]), text, flags=re.IGNORECASE
    )
    name, colon, level = (part.strip() for part in text.partition(":"))
    if not colon:
        return text
    return f"{name[:1].upper()}{name[1:]}{' : ' if language == 'fr' else ': '}{level}"


def is_translated(text: str, language: str) -> bool:
    """False when it has a word that is not in the list."""
    known = fold(" ".join(FRENCH.values() if language == "fr" else FRENCH)).split()
    return all(word in known for word in re.findall(r"[a-z]{3,}", fold(text)))
