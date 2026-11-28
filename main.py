from src.profile_reader import extract_cv


def main():
    print("=" * 50)
    print("          AI INTERNSHIP HUNTER")
    print("=" * 50)

    try:
        cv_text = extract_cv()

        print("\n[OK] Candidate CV successfully loaded.")
        print(f"[OK] Extracted characters: {len(cv_text)}")

        print("\nNEXT MODULE:")
        print("AI Candidate Profile Analysis")

    except (FileNotFoundError, ValueError) as error:
        print(f"\n[ERROR] {error}")

    except Exception as error:
        print(f"\n[UNEXPECTED ERROR] {error}")


if __name__ == "__main__":
    main()
