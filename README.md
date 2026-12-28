# AI Job Hunter

[![CI](https://github.com/amen9999/ai-job-hunter/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/amen9999/ai-job-hunter/actions/workflows/ci.yml)

A Python app that finds the jobs or internships that fit your CV, in any field. You choose the job titles and countries. The app removes your personal details from the CV, searches the offers, and lets Gemini score them. Then it writes a CV and a cover letter for the best ones and asks you yes or no.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-API-8E75B2?logo=googlegemini&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-2-E92063?logo=pydantic&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-database-003B57?logo=sqlite&logoColor=white)
![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="The CV goes through a privacy step, then Gemini turns it into a profile. The job search finds offers, a filter keeps the right kind of job and a database saves them. The matching compares them with the profile. Gemini writes a CV and a letter for the 3 best offers, with facts from the CV and the public pages of the user. After the checks, the dashboard asks yes or no." src="docs/images/architecture-light.svg">
</picture>

1. **Privacy:** the program reads the CV (PDF or Word) and removes the name, emails, phone numbers, links, address, date of birth and the contact line. You can hide more words, such as your school or a company, and nothing is sent before you approve the text.
2. **Profile:** Gemini reads the anonymized text and lists the skills, with evidence from the CV for each one.
3. **Search:** the [JSearch API](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) looks for each job title in each country. For an internship, it adds the local word, such as "stage" or "Praktikum". When its limit is reached, the app uses Tavily or DuckDuckGo until the limit resets. When a result is a page with a list of jobs, the app follows its links.
4. **Filter:** the app keeps internships, or jobs of your level. The job title decides first, so an internship that mentions "the engineering manager" is kept. For a job, the years of experience in the text count too.
5. **Check:** the app opens the page of each offer and moves the closed ones to their own list.
6. **Matching:** Gemini reads the new offers in groups of 20, starting with the right job titles and the most skills shared with the CV. It also knows your search and your other wishes. It gives each one a score from 0 to 100, a reason, the missing skills, the deadline and the start. A date is only kept if its exact words are in the offer, and an offer whose date has passed is closed.
7. **Database:** every offer is saved, so Gemini reads it again only when your CV or your search changes.

## Yes or no

One click searches, checks and scores the offers, then writes the CV and the cover letter for the 3 best ones (score of 70 or more). The dashboard shows them one at a time, and you only answer **Yes**, **No** or **Later**.

Before you answer, you see both documents, the ATS check of the new CV, and an evaluation: what is strong, what is weak, and what to verify. The evaluation is the opinion of an AI, and not a promise about the recruiter.

After a yes, you get the files, the application page, and the usual answers ready to copy. If the offer gives an email address for applications, a button opens your own email program with the message. **You always send the application yourself.** Most job sites forbid automatic applications and can block your account.

On Windows, the dashboard can start this search every day and open when offers wait for you. A daily run searches only some of your countries, about 6 requests, to stay under the 200 free requests of JSearch each month.

This example uses an invented offer and CV:

![The question for one offer: its score, the new CV and letter, the ATS check, the evaluation, and the buttons Yes, No, Later and Correct](docs/images/dashboard.png)

**All offers** has the full list, where you can sort by hand and prepare any other offer.

## Prepare an application

For each offer, one button writes a CV and a cover letter together, in the language of the offer (French or English), as PDF and Word files.

- **CV:** a headline and summary for this offer, clearer points, the tools that your jobs and projects name but your list of skills forgets, and the parts that fit the offer first.
- **Cover letter:** the app chooses the lines of your CV that fit the offer, and Gemini turns each one into a sentence. The app writes the rest itself, such as the greeting.
- **Facts from your pages:** once a day, the app reads the public GitHub projects and the portfolio linked in your CV. It finds your languages, what you look for, and real numbers about your jobs and projects. Each fact keeps the words that prove it. When a project is not clearly the one in your CV, or was made by a team, the app asks you first.
- **ATS check:** many companies store CVs in an applicant tracking system, which reads their text and searches words. The check shows which skills of the offer your CV has, writes in another way or misses, and what makes your file hard to read. It runs on your computer and gives no score, because each system is different.

**Nothing should be invented.** Rules compare the names, numbers and claims of each new line with the line of the CV that it comes from. Then a second request to Gemini compares only these two lines. A line that fails is written again, and after a second failure your own words are kept, or the line is left out if it can't be translated. A missing skill is shown, and never added. You see each change next to your own words and can correct it before the download.

Your name, contact details and links are added on your computer, and never sent to Gemini. They are also removed from the text of your public pages.

## Run it

You need Python 3.11 or newer, a [Gemini API key](https://aistudio.google.com/apikey) and a [JSearch key](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) from RapidAPI.

**1. Install:**

```bash
git clone https://github.com/amen9999/ai-job-hunter.git
cd ai-job-hunter
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Windows: copy .env.example .env
```

**2. Fill in `.env`** with your two keys and your full name. The name is only used to remove it from the CV. A free [Tavily](https://app.tavily.com) key is optional.

**3. Start the dashboard:**

```bash
streamlit run dashboard.py
```

Add your CV and check the text that Gemini will read. Then fill in your search and click **Find new offers**. The dashboard only opens on your own computer.

### Your search

| Setting | What it does |
|---|---|
| Kind | Jobs, or internships and apprenticeships |
| Job titles | One search for each title. A title in the language of the country finds more offers |
| Countries | One or more of the 33 countries in [`countries.py`](job_hunter/countries.py) |
| Level | Junior, middle, senior or any, for jobs only |
| City, remote only | Optional, to search in one place or from home |
| I can start from | Marks the offers that start before this date |
| Other wishes | Free text that Gemini uses for the score, such as "a small company". A length such as "5 to 7 months" is also written in the CV and letter |

Your search is saved in `data/search.json`. Git ignores this file, like your CV, your keys and your offers.

Each job title in each country is one request to JSearch: 2 titles in 5 countries make 10. The dashboard shows the number before you search.

### Without the dashboard

Save your CV as `cv/original_cv.pdf` or `cv/original_cv.docx`, then:

```bash
python main.py privacy                        # shows what Gemini will read, and sends nothing
python main.py                                # runs every step with your saved search
python main.py auto                           # the daily run: some countries, then the CV and letter
python main.py --kind job --level junior --roles "Data Analyst" --countries France
```

The options change your saved search for one run only.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use an invented CV and fake answers, so they need no key. GitHub Actions runs them on every push.

## Limitations

- Personal details are found with rules, so an unusual format can be missed. Read the anonymized text before you approve it, and hide what is left.
- A line of your CV with a hidden word is not used in the letter, and stays as it is in the CV.
- Tavily and DuckDuckGo find web pages, so their offers can be less complete than those of JSearch. Some sites refuse to be read by a program.
- For the same reason, a closed offer can still be shown. The dashboard marks the offers that could not be checked.
- The words for an internship or a level are known in the main languages of the listed countries. The languages other than English and French have been tested less.
- The list of known skills covers IT and common tools of other fields. The others are found by Gemini only.
- Facts are only found on GitHub, on a `github.io` site and on websites linked in your CV. LinkedIn refuses to be read by a program.
- The ATS check has not been compared with a real applicant tracking system.
- The checks of the CV and the letter are strict but not perfect. Read and correct every line before you send them.
- The new CV has one simple design, and not the one of your own CV. Columns are read one after the other when each one has a section title.
- The PDF files only have the letters of Western European languages. The Word files have them all.
- The scores come from an AI model and can change a little between runs. Read the offer before you apply.
