import json
from pathlib import Path


PROFILE_FILE = Path(
    "data/candidate_profile.json"
)

JOBS_FILE = Path(
    "data/internships.json"
)

OUTPUT_FILE = Path(
    "data/scored_internships.json"
)


with open(
    PROFILE_FILE,
    "r",
    encoding="utf-8",
) as f:

    profile = json.load(f)


with open(
    JOBS_FILE,
    "r",
    encoding="utf-8",
) as f:

    jobs = json.load(f)


candidate_skills = []

for skill in profile.get(
    "technical_skills",
    [],
):

    name = skill.get(
        "name",
        ""
    ).lower()

    if name:
        candidate_skills.append(name)


scored_jobs = []

for job in jobs:

    description = str(
        job.get(
            "description",
            ""
        )
    ).lower()

    score = 0
    matched_skills = []

    for skill in candidate_skills:

        if skill in description:

            score += 10

            matched_skills.append(skill)

    job["score"] = score

    job["matched_skills"] = matched_skills

    scored_jobs.append(job)


scored_jobs.sort(
    key=lambda x: x["score"],
    reverse=True,
)

with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8",
) as f:

    json.dump(
        scored_jobs,
        f,
        indent=4,
        ensure_ascii=False,
    )

print(
    f"Scored {len(scored_jobs)} jobs"
)

if scored_jobs:

    print()

    print(
        "Top Match:"
    )

    print(
        scored_jobs[0]["title"]
    )

    print(
        f"Score: {scored_jobs[0]['score']}"
    )

    print(
        f"Skills: {scored_jobs[0]['matched_skills']}"
    )