import json

with open(
    "data/internships.json",
    "r",
    encoding="utf-8",
) as f:
    jobs = json.load(f)

print(f"Jobs: {len(jobs)}")

for job in jobs[:20]:

    print()
    print(job["title"])
    print(job["location"])