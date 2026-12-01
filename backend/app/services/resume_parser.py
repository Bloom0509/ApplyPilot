import re
import threading
from functools import lru_cache
from io import BytesIO

from docx import Document
from pypdf import PdfReader


MAX_OCR_PAGES = 20
MIN_PAGE_TEXT_FOR_OCR = 40
MAX_OCR_IMAGE_DIMENSION = 2500
_ocr_lock = threading.Lock()


class ResumeOCRUnavailableError(RuntimeError):
    """Raised when scanned PDF text is needed but OCR dependencies are unavailable."""


@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        from rapidocr import RapidOCR

        return RapidOCR()
    except (ImportError, RuntimeError) as error:
        raise ResumeOCRUnavailableError(
            "Scanned PDF OCR is unavailable. Reinstall the backend dependencies and try again."
        ) from error


def _extract_pdf_text(content: bytes) -> str:
    pages = PdfReader(BytesIO(content)).pages
    page_texts = [page.extract_text() or "" for page in pages]
    pages_needing_ocr = [index for index, text in enumerate(page_texts) if len(text.strip()) < MIN_PAGE_TEXT_FOR_OCR]
    if not pages_needing_ocr:
        return "\n".join(page_texts)
    if len(pages_needing_ocr) > MAX_OCR_PAGES:
        raise ValueError(f"Scanned PDFs can contain at most {MAX_OCR_PAGES} pages for OCR.")

    try:
        import pymupdf
    except ImportError as error:
        raise ResumeOCRUnavailableError(
            "Scanned PDF OCR is unavailable. Reinstall the backend dependencies and try again."
        ) from error

    engine = _ocr_engine()
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            for index in pages_needing_ocr:
                page = document[index]
                largest_page_dimension = max(float(page.rect.width), float(page.rect.height), 1.0)
                scale = min(2.0, MAX_OCR_IMAGE_DIMENSION / largest_page_dimension)
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                with _ocr_lock:
                    result = engine(pixmap.tobytes("png"))
                ocr_text = "\n".join(result.txts or ())
                if ocr_text.strip():
                    page_texts[index] = "\n".join(part for part in (page_texts[index], ocr_text) if part.strip())
    except ResumeOCRUnavailableError:
        raise
    except Exception as error:
        raise ValueError("OCR could not read this scanned PDF. Try a clearer PDF or paste the resume text instead.") from error
    return "\n".join(page_texts)

SKILLS = (
    "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "C#", "Go", "Rust", "Ruby", "PHP", "Swift", "Kotlin",
    "React", "Angular", "Vue", "Node.js", "FastAPI", "Django", "Flask", "Spring", ".NET", "HTML", "CSS",
    "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Elasticsearch", "GraphQL", "REST", "Apache Kafka",
    "AWS", "Azure", "Google Cloud", "Docker", "Kubernetes", "Terraform", "Linux", "Git", "CI/CD",
    "Machine Learning", "Deep Learning", "Natural Language Processing", "Generative AI", "PyTorch", "TensorFlow", "scikit-learn",
    "Pandas", "NumPy", "Data Analysis", "Power BI", "Tableau", "Excel", "Figma", "Product Management", "Agile",
)


def read_resume(filename: str, content: bytes) -> str:
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix == "pdf":
        text = _extract_pdf_text(content)
    elif suffix == "docx":
        document = Document(BytesIO(content))
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        table_text = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        text = "\n".join(paragraphs + table_text)
    elif suffix == "txt":
        text = content.decode("utf-8-sig")
    else:
        raise ValueError("Upload a PDF, DOCX, or TXT resume")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("No text could be extracted. Try a clearer scan or paste the resume text instead.")
    if len(text) > 50_000:
        raise ValueError("The extracted resume is too long (maximum 50,000 characters)")
    return text


def _section(text: str, names: str) -> str | None:
    lines = text.splitlines()
    start = None
    collected: list[str] = []
    heading = re.compile(rf"^\s*(?:{names})\s*[:\-]?\s*$", re.IGNORECASE)
    any_heading = re.compile(r"^\s*(?:experience|employment|work history|education|skills|technical skills|technologies|projects|certifications|summary|profile|objective)\s*[:\-]?\s*$", re.IGNORECASE)
    for line in lines:
        if start is None:
            if heading.fullmatch(line):
                start = True
            continue
        if any_heading.fullmatch(line):
            break
        if line.strip():
            collected.append(line.strip())
    value = "\n".join(collected).strip()
    return value[:12_000] or None


def suggest_profile(text: str) -> dict:
    lines = [line.strip(" |\t") for line in text.splitlines() if line.strip()]
    full_name = None
    for line in lines[:5]:
        if "@" in line or re.search(r"(?:\+?\d[\d .()\-]{7,}\d)", line) or "http" in line.lower():
            continue
        candidate = re.split(r"\s+[|•]\s+", line)[0].strip()
        if len(candidate) <= 100 and re.fullmatch(r"[\w][\w .’'-]*", candidate, flags=re.UNICODE):
            full_name = candidate
            break

    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.IGNORECASE)
    lowered = text.casefold()
    matched_skills = [skill for skill in SKILLS if re.search(rf"(?<![\w]){re.escape(skill.casefold())}(?![\w])", lowered)]

    role_match = re.search(r"(?:target|desired)\s+roles?\s*:\s*(.+)", text, re.IGNORECASE)
    location_match = re.search(r"(?:preferred\s+)?locations?\s*:\s*(.+)", text, re.IGNORECASE)
    return {
        "full_name": full_name or "",
        "email": email_match.group(0) if email_match else None,
        "target_roles": [item.strip() for item in re.split(r"[,;|]", role_match.group(1)) if item.strip()] if role_match else [],
        "preferred_locations": [item.strip() for item in re.split(r"[,;|]", location_match.group(1)) if item.strip()] if location_match else [],
        "work_preferences": [],
        "experience": _section(text, r"experience|employment|work history"),
        "education": _section(text, r"education"),
        "skills": matched_skills,
        "resume_text": text,
    }
