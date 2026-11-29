from src.discovery.providers.jsearch_provider import search_jsearch

queries = [
    "DevOps internship France",
    "Cloud internship France",
    "DevOps intern Belgium",
    "Cloud intern Netherlands",
]

for query in queries:
    jobs = search_jsearch(query)

    print(f"\n{query}")
    print(f"Results: {len(jobs)}")

    if jobs:
        print(jobs[0]["job_title"])