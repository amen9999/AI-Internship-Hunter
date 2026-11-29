import os
import requests

from dotenv import load_dotenv

load_dotenv()


def search_jsearch(
    query: str,
    country_code: str = "us",
):

    api_key = os.getenv("JSEARCH_API_KEY")

    url = "https://jsearch.p.rapidapi.com/search-v2"

    querystring = {
        "query": query,
        "num_pages": "1",
        "date_posted": "all",
        "country": country_code,
    }

    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }

    response = requests.get(
        url,
        headers=headers,
        params=querystring,
        timeout=30,
    )

    if response.status_code != 200:
        print(
            f"Search failed ({country_code}): "
            f"{response.status_code}"
        )
        return []

    data = response.json()

    jobs = data.get(
        "data",
        {},
    ).get(
        "jobs",
        [],
    )

    return jobs