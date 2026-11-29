from src.discovery.providers.jsearch_provider import search_jsearch
from src.utils import extract_url

jobs = search_jsearch("DevOps Engineer")

raw_url = jobs[0]["job_apply_link"]

print("RAW:")
print(raw_url)

print("\nCLEAN:")
print(extract_url(raw_url))