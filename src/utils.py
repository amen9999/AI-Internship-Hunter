def extract_url(text: str) -> str:

    if not text:
        return ""

    start = text.find("https://")

    if start == -1:
        return text

    end = text.find('"', start)

    if end == -1:
        return text[start:]

    return text[start:end]
