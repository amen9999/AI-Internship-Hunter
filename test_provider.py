from src.discovery.providers.jsearch_provider import search_jsearch

jobs = search_jsearch(
    "Cloud Engineer",
    "fr",
)

print(f"Found {len(jobs)} jobs")

if jobs:
    print()
    print("Title:")
    print(jobs[0]["job_title"])

    print()
    print("Location:")
    print(jobs[0]["job_location"])