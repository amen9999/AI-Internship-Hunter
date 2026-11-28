import os
import requests

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("JSEARCH_API_KEY")

url = "https://jsearch.p.rapidapi.com/search-v2"

querystring = {
    "query": "DevOps internship France",
    "num_pages": "1",
    "country": "fr",
    "date_posted": "all",
}

headers = {
    "X-RapidAPI-Key": API_KEY,
    "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
}

response = requests.get(
    url,
    headers=headers,
    params=querystring,
    timeout=30,
)

print("Status:", response.status_code)

data = response.json()

print(data)