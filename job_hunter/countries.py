"""The countries where the app can search."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Country:
    code: str
    # The word for "internship" that is added to the search in this country
    internship: str = "internship"


COUNTRIES = {
    "Algeria": Country("dz", "stage"),
    "Australia": Country("au"),
    "Austria": Country("at", "Praktikum"),
    "Belgium": Country("be", "stage"),
    "Brazil": Country("br", "estágio"),
    "Canada": Country("ca"),
    "Denmark": Country("dk", "praktik"),
    "Egypt": Country("eg"),
    "Finland": Country("fi", "harjoittelu"),
    "France": Country("fr", "stage"),
    "Germany": Country("de", "Praktikum"),
    "India": Country("in"),
    "Ireland": Country("ie"),
    "Italy": Country("it", "stage"),
    "Luxembourg": Country("lu", "stage"),
    "Mexico": Country("mx", "prácticas"),
    "Morocco": Country("ma", "stage"),
    "Netherlands": Country("nl", "stage"),
    "New Zealand": Country("nz"),
    "Norway": Country("no"),
    "Poland": Country("pl", "staż"),
    "Portugal": Country("pt", "estágio"),
    "Qatar": Country("qa"),
    "Saudi Arabia": Country("sa"),
    "Singapore": Country("sg"),
    "South Africa": Country("za"),
    "Spain": Country("es", "prácticas"),
    "Sweden": Country("se", "praktik"),
    "Switzerland": Country("ch"),
    "Tunisia": Country("tn", "stage"),
    "United Arab Emirates": Country("ae"),
    "United Kingdom": Country("gb"),
    "United States": Country("us"),
}
