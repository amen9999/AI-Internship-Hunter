import json
from pathlib import Path

from config.search_config import (
    TARGET_ROLES,
    TARGET_COUNTRIES,
    COUNTRY_CODES,
    POSITIVE_KEYWORDS,
    NEGATIVE_KEYWORDS,
)

from src.discovery.providers.jsearch_provider import (
    search_jsearch,
)


def is_internship(job) -> bool:

    text = " ".join(
        [
            str(job.get("job_title", "")),
            str(job.get("job_description", "")),
        ]
    ).lower()

    positive = any(
        keyword in text
        for keyword in POSITIVE_KEYWORDS
    )

    negative = any(
        keyword in text
        for keyword in NEGATIVE_KEYWORDS
    )

    return positive and not negative

all_jobs = []
seen_ids = set()

for country in TARGET_COUNTRIES:

    country_code = COUNTRY_CODES[country]

    print(f"\n=== {country} ===")

    for role in TARGET_ROLES:

        print(f"Searching: {role}")

        jobs = search_jsearch(
            role,
            country_code,
        )

        print(f"Found: {len(jobs)}")

        for job in jobs:

            job_id = job.get("job_id")

            if job_id in seen_ids:
                continue

            seen_ids.add(job_id)

            all_jobs.append(job)

print()
print(f"Collected {len(all_jobs)} unique jobs")

filtered_jobs = []

for job in all_jobs:

    if is_internship(job):

        filtered_jobs.append(
            {
                "title": job.get("job_title"),
                "company": job.get("employer_name"),
                "location": job.get("job_location"),
                "country": job.get("job_country"),
                "description": job.get("job_description"),
                "url": job.get("job_apply_link"),
                "source": job.get("job_publisher"),
            }
        )

print(f"Internship matches: {len(filtered_jobs)}")

Path("data").mkdir(
    exist_ok=True
)

with open(
    "data/internships.json",
    "w",
    encoding="utf-8",
) as f:

    json.dump(
        filtered_jobs,
        f,
        indent=4,
        ensure_ascii=False,
    )

print("Saved data/internships.json")