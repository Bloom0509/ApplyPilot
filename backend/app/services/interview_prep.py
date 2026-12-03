import re

from app.api.v1.schemas.interview_prep import InterviewPracticeQuestion

_SKILLS = (
    "python", "javascript", "typescript", "react", "fastapi", "django", "flask", "java", "c++", "c#", "go",
    "rust", "sql", "postgresql", "mysql", "mongodb", "redis", "aws", "azure", "gcp", "docker", "kubernetes",
    "terraform", "linux", "git", "rest api", "graphql", "microservices", "machine learning", "deep learning",
    "data analysis", "data engineering", "pytorch", "tensorflow", "scikit-learn", "pandas", "excel", "tableau",
    "power bi", "product management", "project management", "salesforce", "figma", "ux", "ui/ux", "seo",
    "marketing", "agile", "scrum", "communication", "leadership", "stakeholder management", "customer support",
)


def _clean_excerpt(value: str, limit: int = 180) -> str:
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n-•*·")
    if len(value) <= limit:
        return value.rstrip(".,;:")
    shortened = value[:limit].rsplit(" ", 1)[0]
    return shortened.rstrip(".,;:") + "…"


def _requirements(description: str) -> list[str]:
    candidates: list[str] = []
    for line in description.splitlines():
        clean = _clean_excerpt(line)
        if len(clean) >= 18 and (line.lstrip().startswith(("-", "•", "*", "·")) or len(clean) <= 135):
            candidates.append(clean)
    if not candidates:
        candidates = [_clean_excerpt(part) for part in re.split(r"(?<=[.!?])\s+", description) if len(part.strip()) >= 24]
    result: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
        if len(result) == 3:
            break
    return result


def _relevant_skills(description: str, skills: list[str]) -> list[str]:
    text = description.casefold()
    return [skill for skill in skills if skill.strip() and _contains_phrase(text, skill.strip())][:4]


def _job_keywords(description: str) -> list[str]:
    text = description.casefold()
    return [skill.strip() for skill in _SKILLS if _contains_phrase(text, skill.strip())][:5]


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase.casefold())}(?![a-z0-9])", text) is not None


def generate_interview_questions(*, profile, job_title: str, company: str, job_description: str) -> list[InterviewPracticeQuestion]:
    skills = list(profile.skills or [])
    matched_skills = _relevant_skills(job_description, skills)
    requirements = _requirements(job_description)
    profile_context = " ".join(filter(None, [profile.experience, profile.education, profile.resume_text])).casefold()
    job_skills = _job_keywords(job_description)
    questions: list[InterviewPracticeQuestion] = [
        InterviewPracticeQuestion(
            category="Role fit",
            question=f"What interests you about the {job_title} role at {company}, and which part of the job description best matches your next career step?",
            rationale="Connects your motivation to this specific role and employer.",
            profile_connection=(f"Your stated target roles include {', '.join(profile.target_roles[:3])}." if profile.target_roles else None),
        )
    ]

    for requirement in requirements[:3]:
        questions.append(InterviewPracticeQuestion(
            category="Job requirement",
            question=f"The listing says: “{requirement}.” How would you approach this, and what relevant example can you share?",
            rationale="Turns a responsibility or qualification from the job description into a role-specific prompt.",
        ))

    if matched_skills:
        skills_text = ", ".join(matched_skills[:3])
        questions.append(InterviewPracticeQuestion(
            category="Skills",
            question=f"Where have you used {skills_text} to solve a problem, and how would you apply that experience in this role?",
            rationale="Focuses on skills named in both the job description and your saved profile.",
            profile_connection=f"Listed in your profile and relevant to this job: {skills_text}.",
        ))
    elif job_skills:
        skill = job_skills[0]
        questions.append(InterviewPracticeQuestion(
            category="Skills",
            question=f"The listing highlights {skill}. What related work, study, or hands-on practice would you use to show your readiness?",
            rationale="Provides a focused prompt around a skill called out in the listing.",
            profile_connection="Your saved skills do not explicitly list this term; use a truthful adjacent example if you have one.",
        ))
    else:
        questions.append(InterviewPracticeQuestion(
            category="Skills",
            question="Which skill in the job description is strongest for you, and what concrete result shows your proficiency?",
            rationale="Helps you choose evidence that supports a core qualification for the role.",
        ))

    experience = _clean_excerpt(profile.experience or "", 115)
    if experience:
        questions.append(InterviewPracticeQuestion(
            category="Experience",
            question="Walk me through a project or responsibility from your experience that is most relevant to this role. What did you own and what changed as a result?",
            rationale="Encourages a specific example with clear ownership and outcomes.",
            profile_connection=f"Your profile includes: “{experience}”. Prepare a concrete example that supports it.",
        ))
    elif profile.resume_text:
        questions.append(InterviewPracticeQuestion(
            category="Experience",
            question="Which project from your resume best prepares you for this role? Describe the challenge, your contribution, and the outcome.",
            rationale="Turns resume details into an interview story without assuming unlisted experience.",
        ))
    else:
        questions.append(InterviewPracticeQuestion(
            category="Experience",
            question="Tell me about a project, course, or responsibility that best prepares you for this role. What was your contribution and result?",
            rationale="Offers an experience prompt that also works for early-career candidates.",
        ))

    questions.append(InterviewPracticeQuestion(
        category="Behavioral",
        question="Tell me about a time you had to make progress with an unclear requirement or changing priority. How did you decide what to do?",
        rationale="Practices explaining judgment, communication, and adaptability with a real example.",
    ))

    unmatched = [skill for skill in job_skills if skill.casefold() not in profile_context and skill.casefold() not in {s.casefold() for s in skills}]
    focus = unmatched[0] if unmatched else (requirements[0] if requirements else "the role's main responsibilities")
    questions.append(InterviewPracticeQuestion(
        category="Growth",
        question=(f"How would you build confidence in {focus} during your first few months, and what support or milestones would help?"),
        rationale="Prepares you to discuss a learning area constructively and with a practical plan.",
    ))
    return questions
