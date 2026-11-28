from src.discovery.providers.brave_provider import search_brave


def discover_internships():
    internships = []

    internships.extend(search_brave())

    return internships