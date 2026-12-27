# AI Internship Hunter

[![CI](https://github.com/amen9999/ai-internship-hunter/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/amen9999/ai-internship-hunter/actions/workflows/ci.yml)

A Python program that finds Cloud and DevOps internships that fit your CV. It removes your personal details from the CV, searches job offers in 11 countries, keeps the internships, and lets Gemini score them and explain each score.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-API-8E75B2?logo=googlegemini&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-2-E92063?logo=pydantic&logoColor=white)
![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="The CV goes through a privacy step, then Gemini turns it into a profile. JSearch finds offers, duplicates are removed and a filter keeps the internships. The matching compares them with the profile and writes a report." src="docs/images/architecture-light.svg">
</picture>

1. **Privacy:** the program reads the CV (PDF or Word) and removes the name, emails, phone numbers, links, address, date of birth and the contact line.
2. **Profile:** Gemini reads the anonymized text and lists the skills, with evidence from the CV for each one.
3. **Search:** the [JSearch API](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) looks for each role in each country, with the local word for "internship".
4. **Filter:** the job title decides first, so an internship that mentions "the engineering manager" is kept, and a job in an "international" company that asks for 5 years of experience is not.
5. **Matching:** offers with the right job title come first, then those that share the most skills with the CV ("Java" doesn't match "JavaScript"). Gemini reads the first 20 and gives each a score from 0 to 100, a reason and the missing skills.

The result is a web page, sorted by score. This example uses invented offers:

![The report: three offers with a score, a link, a reason, the skills found in the CV and the missing ones](docs/images/report.png)

## Run it

You need Python 3.11 or newer, a [Gemini API key](https://aistudio.google.com/apikey) and a [JSearch key](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) from RapidAPI.

**1. Install:**

```bash
git clone https://github.com/amen9999/ai-internship-hunter.git
cd ai-internship-hunter
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Windows: copy .env.example .env
```

**2. Fill in `.env`** with your two keys and your full name. The name is only used to remove it from the CV.

**3. Add your CV** as `cv/original_cv.pdf` or `cv/original_cv.docx`.

**4. Check what will be sent.** This command sends nothing. It writes the anonymized text to `data/anonymized_cv.txt`:

```bash
python main.py privacy
```

**5. Run everything**, then open `data/report.html`:

```bash
python main.py
```

A full run makes 22 JSearch searches. To make fewer, choose the countries:

```bash
python main.py --countries Tunisia France
```

You can also run one step at a time: `python main.py profile`, `search` or `match`. The roles and countries are in [`config.py`](internship_hunter/config.py).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use an invented CV and fake answers, so they need no key. GitHub Actions runs them on every push.

## Limitations

- Personal details are found with rules, so an unusual format can be missed, such as a city on a line of its own. Read `data/anonymized_cv.txt` before the first run.
- School and company names stay in the text, because they are part of the profile.
- The scores come from an AI model and can change a little between runs. Read the offer before you apply.
