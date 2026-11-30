import html
import json
import re
import threading
import time
from datetime import datetime, timezone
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
    return JobListing(
        id=str(raw.get("slug") or url),
        title=title[:300],
        company=str(raw.get("company_name") or "Company not listed")[:200],
        location=str(raw.get("location") or "Location not listed")[:300],
        url=url,
        description=_plain_text(str(raw.get("description") or ""))[:1200],
        remote=bool(raw.get("remote", False)),
        tags=[str(tag)[:100] for tag in tags[:30]],
        job_types=[str(job_type)[:100] for job_type in job_types[:20]],
        posted_at=posted_at,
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
    salary = str(raw.get("salary") or "").strip()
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
        source="Remotive",
    )


def _matches(job: JobListing, query_terms: list[str], location_term: str, remote: bool | None, type_term: str) -> bool:
    searchable = " ".join([job.title, job.company, job.description, *job.tags, *job.job_types]).casefold()
    if query_terms and not all(term in searchable for term in query_terms):
        return False
    if location_term and location_term not in job.location.casefold():
        return False
    if remote is not None and job.remote != remote:
        return False
    if type_term and not any(type_term in value.casefold() for value in job.job_types):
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
) -> tuple[list[JobListing], int, int | None, str]:
    query_terms = [term.casefold() for term in (query or "").split() if term]
    location_term = (location or "").strip().casefold()
    type_term = (job_type or "").strip().casefold()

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
                    and _matches(job, query_terms, location_term, remote, type_term)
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
                and _matches(job, query_terms, location_term, remote, type_term)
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
