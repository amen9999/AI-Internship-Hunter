from src.discovery.providers.jsearch_provider import search_jsearch

jobs = search_jsearch("DevOps Engineer")

print(jobs[0]["job_apply_link"])