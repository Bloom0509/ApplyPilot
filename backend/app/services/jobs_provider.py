import html
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from app.api.v1.schemas.jobs import JobListing

BASE_URL = "https://www.arbeitnow.com/api/job-board-api"
REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
ARBEITNOW_CACHE_TTL_SECONDS = 300
REMOTIVE_CACHE_TTL_SECONDS = 6 * 60 * 60
REMOTIVE_PAGE_SIZE = 30
_arbeitnow_cache: dict[int, tuple[float, dict]] = {}
_remotive_cache: tuple[float, list[dict]] | None = None
_cache_lock = threading.Lock()


class JobSourceError(Exception):
    pass


def _fetch_json(url: str) -> dict:
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "ApplyPilot/0.1 (+https://github.com/Bloom0509/ApplyPilot)"},
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise JobSourceError("A live job source is temporarily unavailable. Try again shortly.") from error
    if not isinstance(payload, dict):
        raise JobSourceError("A live job source returned an unexpected response.")
    return payload


def _fetch_arbeitnow_page(page: int) -> dict:
    now = time.monotonic()
    with _cache_lock:
        cached = _arbeitnow_cache.get(page)
        if cached and now - cached[0] < ARBEITNOW_CACHE_TTL_SECONDS:
            return cached[1]

    payload = _fetch_json(f"{BASE_URL}?{urlencode({'page': page})}")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise JobSourceError("Arbeitnow returned an unexpected response.")

    with _cache_lock:
        _arbeitnow_cache[page] = (time.monotonic(), payload)
    return payload


def _fetch_remotive_jobs() -> list[dict]:
    global _remotive_cache
    with _cache_lock:
        now = time.monotonic()
        if _remotive_cache and now - _remotive_cache[0] < REMOTIVE_CACHE_TTL_SECONDS:
            return _remotive_cache[1]
        payload = _fetch_json(REMOTIVE_URL)
        jobs = payload.get("jobs")
        if not isinstance(jobs, list) or not all(isinstance(job, dict) for job in jobs):
            raise JobSourceError("Remotive returned an unexpected response.")
        _remotive_cache = (time.monotonic(), jobs)
        return jobs


def _plain_text(value: str) -> str:
    without_tags = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", value or "", flags=re.IGNORECASE | re.DOTALL)
    without_tags = re.sub(r"<[^>]+>", " ", without_tags)
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def _salary_details(raw_salary: str) -> tuple[str | None, float | None, float | None, str | None, str | None]:
    salary = _plain_text(raw_salary)[:200]
    if not salary:
        return None, None, None, None, None

    upper = salary.upper()
    currency = next((code for code in ("USD", "EUR", "GBP", "INR", "CAD", "AUD", "NZD", "CHF", "SGD") if re.search(rf"\b{code}\b", upper)), None)
    if currency is None:
        currency = next((code for symbol, code in (("C$", "CAD"), ("A$", "AUD"), ("€", "EUR"), ("£", "GBP"), ("₹", "INR"), ("$", "USD")) if symbol in salary), None)

    if re.search(r"\b(hour|hourly|hr)\b|/(h|hr|hour)\b", salary, re.IGNORECASE):
        period = "hour"
    elif re.search(r"\b(month|monthly|per month)\b|/(mo|month)\b", salary, re.IGNORECASE):
        period = "month"
    elif re.search(r"\b(year|yearly|annual|annually|per annum)\b|/(yr|year)\b", salary, re.IGNORECASE):
        period = "year"
    else:
        period = None

    matches = re.findall(r"(?<!\w)(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?", salary)
    amounts: list[float] = []
    for number, suffix in matches[:2]:
        value = float(number.replace(",", ""))
        if suffix.casefold() == "k":
            value *= 1_000
        elif suffix.casefold() == "m":
            value *= 1_000_000
        amounts.append(value)
    if not amounts or not currency:
        return salary, None, None, currency, period
    if period is None:
        period = "unspecified"
    if len(amounts) == 1:
        amounts.append(amounts[0])
    return salary, min(amounts), max(amounts), currency, period


def _experience_level(raw: dict, title: str, description: str) -> str | None:
    structured = " ".join(str(raw.get(key) or "") for key in ("experience_level", "seniority", "career_level")).casefold()
    text = f"{structured} {title} {description[:600]}".casefold()
    if re.search(r"\b(intern(ship)?|co[- ]?op)\b", text):
        return "internship"
    if re.search(r"\b(lead|principal|staff|director|head of|vp|vice president|executive)\b", text):
        return "lead"
    if re.search(r"\b(senior|sr\.?|experienced|expert)\b", text):
        return "senior"
    if re.search(r"\b(mid|mid[- ]level|intermediate)\b", text):
        return "mid"
    if re.search(r"\b(entry|entry[- ]level|junior|jr\.?|graduate|new grad|associate)\b", text):
        return "entry"
    return None


def _arbeitnow_listing(raw: dict) -> JobListing | None:
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("url") or "").strip()
    if not title or not url.startswith("https://"):
        return None
    created_at = raw.get("created_at")
    try:
        posted_at = datetime.fromtimestamp(float(created_at), tz=timezone.utc) if created_at else None
    except (TypeError, ValueError, OSError, OverflowError):
        posted_at = None
    tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    job_types = raw.get("job_types") if isinstance(raw.get("job_types"), list) else []
    description = _plain_text(str(raw.get("description") or ""))
    raw_salary = str(raw.get("salary") or "").strip()
    if not raw_salary:
        match = re.search(r"(?:salary|compensation|pay)\s*[:\-]?\s*([^.;\n]{3,100})", description, re.IGNORECASE)
        raw_salary = match.group(1).strip() if match else ""
    salary, salary_min, salary_max, salary_currency, salary_period = _salary_details(raw_salary)
    return JobListing(
        id=str(raw.get("slug") or url),
        title=title[:300],
        company=str(raw.get("company_name") or "Company not listed")[:200],
        location=str(raw.get("location") or "Location not listed")[:300],
        url=url,
        description=description[:1200],
        remote=bool(raw.get("remote", False)),
        tags=[str(tag)[:100] for tag in tags[:30]],
        job_types=[str(job_type)[:100] for job_type in job_types[:20]],
        posted_at=posted_at,
        salary=salary,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
        salary_period=salary_period,
        experience_level=_experience_level(raw, title, description),
        source="Arbeitnow",
    )


def _remotive_listing(raw: dict) -> JobListing | None:
    title = str(raw.get("title") or "").strip()
    url = str(raw.get("url") or "").strip()
    if not title or not url.startswith("https://"):
        return None
    raw_id = str(raw.get("id") or url)
    try:
        posted_at = datetime.fromisoformat(str(raw.get("publication_date") or "").replace("Z", "+00:00"))
        if posted_at.tzinfo is None:
            posted_at = posted_at.replace(tzinfo=timezone.utc)
    except ValueError:
        posted_at = None
    category = str(raw.get("category") or "").strip()
    tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    if category:
        tags = [category, *tags]
    job_type = str(raw.get("job_type") or "").replace("_", " ").strip()
    location = str(raw.get("candidate_required_location") or "Worldwide").strip()
    salary, salary_min, salary_max, salary_currency, salary_period = _salary_details(str(raw.get("salary") or ""))
    description = _plain_text(str(raw.get("description") or ""))
    if salary:
        description = f"Salary: {salary}. {description}"
    return JobListing(
        id=f"remotive-{raw_id}",
        title=title[:300],
        company=str(raw.get("company_name") or "Company not listed")[:200],
        location=location[:300],
        url=url,
        description=description[:1200],
        remote=True,
        tags=[str(tag)[:100] for tag in tags[:30]],
        job_types=[job_type[:100]] if job_type else [],
        posted_at=posted_at,
        salary=salary,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
        salary_period=salary_period,
        experience_level=_experience_level(raw, title, description),
        source="Remotive",
    )


def _matches(
    job: JobListing,
    query_terms: list[str],
    location_term: str,
    remote: bool | None,
    type_term: str,
    company_term: str,
    experience_level: str | None,
    posted_after: datetime | None,
    salary_min: float | None,
    salary_max: float | None,
    salary_currency: str | None,
    salary_period: str | None,
) -> bool:
    searchable = " ".join([job.title, job.company, job.description, *job.tags, *job.job_types]).casefold()
    if query_terms and not all(term in searchable for term in query_terms):
        return False
    if location_term and location_term not in job.location.casefold():
        return False
    if remote is not None and job.remote != remote:
        return False
    if type_term and not any(type_term in value.casefold() for value in job.job_types):
        return False
    if company_term and company_term not in job.company.casefold():
        return False
    if experience_level and job.experience_level != experience_level:
        return False
    if posted_after and (job.posted_at is None or job.posted_at < posted_after):
        return False
    if salary_min is not None or salary_max is not None:
        if (
            job.salary_min is None
            or job.salary_max is None
            or job.salary_currency != salary_currency
            or job.salary_period != salary_period
        ):
            return False
        if salary_min is not None and job.salary_max < salary_min:
            return False
        if salary_max is not None and job.salary_min > salary_max:
            return False
    return True


def search_jobs(
    *,
    query: str | None,
    location: str | None,
    remote: bool | None,
    job_type: str | None,
    source: str,
    page: int,
    company: str | None = None,
    experience_level: str | None = None,
    posted_within_days: int | None = None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    salary_currency: str | None = None,
    salary_period: str | None = None,
) -> tuple[list[JobListing], int, int | None, str]:
    query_terms = [term.casefold() for term in (query or "").split() if term]
    location_term = (location or "").strip().casefold()
    type_term = (job_type or "").strip().casefold()
    company_term = (company or "").strip().casefold()
    posted_after = datetime.now(timezone.utc) - timedelta(days=posted_within_days) if posted_within_days else None

    selected_sources = ["arbeitnow", "remotive"] if source == "all" else [source]
    results: list[JobListing] = []
    has_next = False
    failures: list[JobSourceError] = []

    for provider in selected_sources:
        try:
            if provider == "remotive":
                matching = [
                    job
                    for raw in _fetch_remotive_jobs()
                    if (job := _remotive_listing(raw)) is not None
                    and _matches(job, query_terms, location_term, remote, type_term, company_term, experience_level, posted_after, salary_min, salary_max, salary_currency, salary_period)
                ]
                start = (page - 1) * REMOTIVE_PAGE_SIZE
                results.extend(matching[start : start + REMOTIVE_PAGE_SIZE])
                has_next = has_next or start + REMOTIVE_PAGE_SIZE < len(matching)
                continue

            source_page = _fetch_arbeitnow_page(page)
            page_jobs = [
                job
                for raw in source_page["data"]
                if isinstance(raw, dict)
                and (job := _arbeitnow_listing(raw)) is not None
                and _matches(job, query_terms, location_term, remote, type_term, company_term, experience_level, posted_after, salary_min, salary_max, salary_currency, salary_period)
            ]
            results.extend(page_jobs)
            next_url = (source_page.get("links") or {}).get("next")
            if next_url:
                try:
                    next_page = int(parse_qs(urlparse(next_url).query).get("page", [page + 1])[0])
                except (TypeError, ValueError):
                    next_page = page + 1
                has_next = has_next or next_page > page
        except JobSourceError as error:
            failures.append(error)

    if failures and len(failures) == len(selected_sources):
        raise failures[0]
    if source == "all":
        source_label = "Arbeitnow and Remotive"
    else:
        source_label = "Arbeitnow" if source == "arbeitnow" else "Remotive"
    return results, len(results), page + 1 if has_next else None, source_label
