"""Turns the anonymized CV into a structured profile."""

from pydantic import BaseModel, Field

from internship_hunter import gemini


class Education(BaseModel):
    institution: str
    degree: str
    dates: str


class Experience(BaseModel):
    position: str
    organization: str
    dates: str
    responsibilities: list[str]


class Project(BaseModel):
    name: str
    details: list[str]


class Skill(BaseModel):
    name: str
    category: str
    evidence: str


class CandidateProfile(BaseModel):
    current_title: str | None = None
    education: list[Education] = Field(default_factory=list)
    technical_skills: list[Skill] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    internship_type: str | None = None
    availability: str | None = None


PROMPT = """
Analyze this anonymized CV and extract a structured candidate profile.

STRICT RULES:
1. Use only information explicitly present in the CV.
2. Never invent skills, qualifications, dates or experience.
3. Give evidence from the CV for every technical skill.
4. List every technology named anywhere in the CV: in the skills, the projects and the experience.
   Write each one as a separate skill, with its usual short name. "Docker/Kubernetes (Helm)" is
   three skills: "Docker", "Kubernetes" and "Helm".
5. Use null or empty lists when information is missing.
6. Do not attempt to identify the candidate.

CV CONTENT:
"""


def analyze_cv(anonymized_cv: str) -> CandidateProfile:
    return gemini.ask(PROMPT + anonymized_cv, CandidateProfile)
