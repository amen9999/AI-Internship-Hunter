from pydantic import BaseModel


class Internship(BaseModel):
    title: str
    company: str
    location: str
    url: str
    description: str
    source: str