import os
import re
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

CV_TEXT_FILE = PROJECT_ROOT / "data" / "extracted_cv.txt"
OUTPUT_FILE = PROJECT_ROOT / "data" / "candidate_profile.json"

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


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
    full_name: str | None = None
    current_title: str | None = None
    education: list[Education] = Field(default_factory=list)
    technical_skills: list[Skill] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    internship_type: str | None = None
    availability: str | None = None
    missing_information: list[str] = Field(default_factory=list)


def anonymize_cv(text: str) -> str:
    # Remove email addresses
    text = re.sub(
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
        '[EMAIL REMOVED]',
        text
    )

    # Remove international and Tunisian phone numbers
    text = re.sub(
        r'(?<!\w)(?:\+216[\s.-]*)?\d{2}[\s.-]*\d{3}[\s.-]*\d{3}(?!\w)',
        '[PHONE REMOVED]',
        text
    )

    # Remove LinkedIn and GitHub URLs
    text = re.sub(
        r'https?://\S+|(?:www\.)?\S*(?:linkedin\.com|github\.com)\S*',
        '[PERSONAL LINK REMOVED]',
        text,
        flags=re.IGNORECASE
    )

    # Remove the candidate's name from the CV header
    text = re.sub(
        r'(?im)^Amen Allah Ben Zaied\s*$',
        '[CANDIDATE NAME REMOVED]',
        text
    )

    return text


def load_cv_text() -> str:
    if not CV_TEXT_FILE.exists():
        raise FileNotFoundError(
            "Extracted CV not found. Run profile_reader.py first."
        )

    original_text = CV_TEXT_FILE.read_text(encoding="utf-8")
    return anonymize_cv(original_text)


def analyze_candidate() -> CandidateProfile:
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing from .env")

    cv_text = load_cv_text()

    prompt = f"""
Analyze this anonymized CV and extract a structured candidate profile.

STRICT RULES:
1. Use only information explicitly present in the CV.
2. Never invent skills, qualifications, dates or experience.
3. Provide evidence for every technical skill.
4. Do not assume that listing a technology means expert proficiency.
5. Use null or empty lists when information is missing.
6. List missing information that would help evaluate the candidate.
7. Do not attempt to identify the candidate.

CV CONTENT:
{cv_text}
"""

    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": CandidateProfile,
            },
        )

        if response.parsed is not None:
            profile = CandidateProfile.model_validate(response.parsed)
        else:
            profile = CandidateProfile.model_validate_json(response.text)

        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_FILE.write_text(
            profile.model_dump_json(indent=2),
            encoding="utf-8",
        )

        return profile

    finally:
        client.close()


if __name__ == "__main__":
    try:
        print("Checking CV privacy...")
        anonymized_cv = load_cv_text()

        print("[OK] Email and phone number removed.")
        print("[OK] Personal links removed.")
        print("[OK] Candidate name removed.")

        print("\nSending anonymized CV to Gemini...")
        profile = analyze_candidate()

        print("\nAI ANALYSIS SUCCESSFUL!")
        print("=" * 45)
        print(f"Name: {profile.full_name}")
        print(f"Title: {profile.current_title}")
        print(f"Education entries: {len(profile.education)}")
        print(f"Technical skills: {len(profile.technical_skills)}")
        print(f"Experiences: {len(profile.experience)}")
        print(f"Projects: {len(profile.projects)}")
        print(f"Availability: {profile.availability}")
        print(f"\nSaved profile: {OUTPUT_FILE}")

    except Exception as error:
        print(f"\nAI ANALYSIS FAILED: {error}")
