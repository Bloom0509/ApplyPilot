import re

from app.api.v1.schemas.materials import MaterialType
from app.db.models import CandidateProfile


def _mentioned(term: str, text: str) -> bool:
    escaped = re.escape(term.strip())
    if not escaped:
        return False
    return re.search(rf"(?<![\w]){escaped}(?![\w])", text, re.IGNORECASE) is not None


def _ranked_profile_values(values: list[str], job_text: str) -> tuple[list[str], list[str]]:
    matched = [value for value in values if _mentioned(value, job_text)]
    other = [value for value in values if value not in matched]
    return matched, other


def generate_material(
    *,
    material_type: MaterialType,
    profile: CandidateProfile,
    job_title: str,
    company: str,
    job_description: str | None,
) -> str:
    job_title = job_title.strip()
    company = company.strip()
    description = job_description or ""
    job_text = f"{job_title}\n{company}\n{description}"
    relevant_skills, other_skills = _ranked_profile_values(profile.skills or [], job_text)
    relevant_roles, other_roles = _ranked_profile_values(profile.target_roles or [], job_text)

    if material_type == "resume":
        skills = relevant_skills + other_skills
        sections = [profile.full_name]
        if profile.email:
            sections.append(profile.email)
        sections.extend([
            "",
            "RESUME DRAFT",
            f"Target role: {job_title}",
            f"Target company: {company}",
            "",
            "PROFILE SUMMARY",
        ])
        if profile.experience:
            sections.append(profile.experience.strip())
        elif profile.resume_text:
            sections.append("Review the imported resume details below and write a concise summary of your experience.")
        else:
            sections.append("Add a short summary of your relevant experience and achievements.")
        if relevant_roles or other_roles:
            sections.extend(["", "TARGET ROLES", ", ".join(relevant_roles + other_roles)])
        if skills:
            skill_heading = "SKILLS MENTIONED IN THE JOB DESCRIPTION" if relevant_skills else "SKILLS FROM YOUR PROFILE"
            sections.extend(["", skill_heading, ", ".join(skills)])
        elif not profile.resume_text:
            sections.extend(["", "SKILLS", "Add skills from your candidate profile."])
        if profile.experience:
            sections.extend(["", "EXPERIENCE", profile.experience.strip()])
        elif not profile.resume_text:
            sections.extend(["", "EXPERIENCE", "Add roles, dates, responsibilities, and measurable achievements."])
        if profile.education:
            sections.extend(["", "EDUCATION", profile.education.strip()])
        elif not profile.resume_text:
            sections.extend(["", "EDUCATION", "Add your education or relevant training."])
        if profile.resume_text:
            sections.extend(["", "IMPORTED RESUME TEXT — REVIEW FOR DUPLICATES", profile.resume_text.strip()])
        return "\n".join(sections).strip()

    skills = relevant_skills or (profile.skills or [])
    role_context = ", ".join(relevant_roles or other_roles)
    lines = [
        "Dear Hiring Team,",
        "",
        f"I am writing to apply for the {job_title} role at {company}.",
    ]
    if role_context:
        lines.append(f"My candidate profile lists {role_context} among my target roles.")
    if skills:
        if relevant_skills:
            lines.append(
                "Skills in my profile that also appear in the job description include "
                f"{', '.join(relevant_skills)}."
            )
        else:
            lines.append(f"My profile lists the following skills: {', '.join(skills)}.")
    if profile.experience:
        lines.extend(["", "My profile describes my experience as:", profile.experience.strip()])
    elif profile.resume_text:
        lines.extend([
            "",
            "I would welcome the opportunity to discuss how my background can contribute to your team.",
        ])
    else:
        lines.extend([
            "",
            "I would welcome the opportunity to discuss how my experience and skills could contribute to your team.",
        ])
    lines.extend([
        "",
        "Thank you for your consideration. I look forward to discussing the role.",
        "",
        "Sincerely,",
        profile.full_name,
    ])
    return "\n".join(lines)
