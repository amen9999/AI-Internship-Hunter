from ddgs import DDGS


SEARCH_QUERIES = [
    '"stage PFE" Cloud DevOps 2027 France',
    '"stage fin d études" DevOps Cloud France',
    '"PFE Cloud Engineer" Tunisie 2027',
    '"stage infrastructure cloud" France',
    '"internship DevOps Cloud 2027 Europe',
]


def search_internships(max_results=10):
    """Search the web for Cloud and DevOps internship opportunities."""

    all_results = []

    print("\nSearching for Cloud & DevOps internships...\n")

    with DDGS() as ddgs:
        for query in SEARCH_QUERIES:
            print(f"Searching: {query}")

            try:
                results = ddgs.text(
                    query,
                    max_results=max_results
                )

                for result in results:
                    all_results.append({
                        "title": result.get("title", ""),
                        "company": "",
                        "url": result.get("href", ""),
                        "description": result.get("body", ""),
                        "search_query": query,
                    })

            except Exception as error:
                print(f"Search failed: {error}")

    # Remove duplicate URLs
    unique_results = {}
    for job in all_results:
        if job["url"]:
            unique_results[job["url"]] = job

    jobs = list(unique_results.values())

    print(f"\nFound {len(jobs)} unique search results.")

    return jobs


if __name__ == "__main__":
    internships = search_internships()

    for index, job in enumerate(internships, start=1):
        print(f"\n{'=' * 60}")
        print(f"JOB {index}: {job['title']}")
        print(f"URL: {job['url']}")
        print(f"DESCRIPTION: {job['description'][:300]}")
