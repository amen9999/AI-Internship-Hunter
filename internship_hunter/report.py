"""Writes the results as a web page."""

from html import escape

from internship_hunter.matching import Match

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Internship matches</title>
<style>
:root {{ color-scheme: light dark; --line: light-dark(#d0d7de, #3d444d);
  --mute: light-dark(#59636e, #9198a1); --link: light-dark(#0969da, #4493f8);
  --yes: light-dark(#1a7f37, #3fb950); }}
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 860px; margin: 40px auto;
  padding: 0 16px; }}
h1 {{ margin-bottom: 0; }}
p {{ margin: 6px 0; }}
article {{ display: flex; gap: 20px; border-top: 1px solid var(--line); padding: 18px 0; }}
h2 {{ font-size: 18px; margin: 0; overflow-wrap: anywhere; }}
a {{ color: var(--link); }}
.score {{ flex: 0 0 64px; font-size: 26px; font-weight: 700; color: var(--yes); }}
.mute {{ color: var(--mute); }}
.none {{ font-size: 14px; font-weight: 400; color: var(--mute); }}
</style>
</head>
<body>
<h1>Internship matches</h1>
<p class="mute">{summary}</p>
{offers}
</body>
</html>
"""


def build_report(matches: list[Match]) -> str:
    scored = sum(match.ai_score is not None for match in matches)
    summary = f"{len(matches)} offers, {scored} scored by Gemini. Check each offer before applying."
    return PAGE.format(
        summary=summary, offers="\n".join(_offer(match) for match in matches) or "<p>No offers.</p>"
    )


def _offer(match: Match) -> str:
    offer = match.offer
    # The offers come from the internet: escape everything, and only link to web addresses
    title = escape(offer.title)
    if offer.url.lower().startswith(("https://", "http://")):
        title = f'<a href="{escape(offer.url)}" rel="noopener noreferrer">{title}</a>'
    score = (
        '<div class="score none">not scored</div>'
        if match.ai_score is None
        else f'<div class="score">{match.ai_score}</div>'
    )
    place = " · ".join(filter(None, (offer.company, offer.location or offer.country, offer.source)))
    lines = [f"<h2>{title}</h2>", f'<p class="mute">{escape(place)}</p>']
    if match.reason:
        lines.append(f"<p>{escape(match.reason)}</p>")
    if match.matched_skills:
        lines.append(f"<p><b>In your CV:</b> {escape(', '.join(match.matched_skills))}</p>")
    if match.missing_skills:
        lines.append(f"<p><b>Missing:</b> {escape(', '.join(match.missing_skills))}</p>")
    return f"<article>{score}<div>{''.join(lines)}</div></article>"
