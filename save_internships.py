import json
from pathlib import Path

from src.discovery.providers.jsearch_provider import search_jsearch


jobs = search_jsearch(
    "DevOps Engineer"
)

internships = []

for job in jobs:

    internships.append(
        {
            "title": job.get("job_title"),
            "company": job.get("employer_name"),
            "location": job.get("job_location"),
            "country": job.get("job_country"),
            "description": job.get("job_description"),
            "url": str(job.get("job_apply_link", "")),
            "source": job.get("job_publisher"),
        }
    )

output_path = Path("data/internships.json")

output_path.parent.mkdir(
    parents=True,
    exist_ok=True,
)

with open(
    output_path,
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        internships,
        f,
        indent=4,
        ensure_ascii=False,
    )

print(
    f"Saved {len(internships)} internships"
)