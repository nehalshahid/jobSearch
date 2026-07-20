"""
Service layer for fetching job listings from external APIs.

Keeping this separate from views.py means:
- views.py stays thin (just handles request/response)
- it's easy to add/swap job sources later
- it's easy to unit test independent of Django's request cycle
"""

import requests
from django.conf import settings


class JobResult:
    """A normalized job listing, regardless of which API it came from."""

    def __init__(self, title, company, location, url, source, salary=None, description=None):
        self.title = title
        self.company = company
        self.location = location
        self.url = url
        self.source = source
        self.salary = salary
        self.description = description


def _matches_keywords(job, keywords):
    """
    Client-side relevance check. Some APIs (Remotive especially) don't
    reliably filter server-side, so we double-check every result actually
    relates to what was searched before showing it.

    Strategy:
    1. Prefer an exact phrase match (e.g. "full stack" as a contiguous phrase)
       against the title first, since that's the strongest signal of relevance.
    2. Fall back to the phrase appearing anywhere in title+description.
    3. Only as a last resort, allow all individual words to match separately —
       common short words (e.g. "full", "stack") are otherwise too noisy.
    """
    if not keywords:
        return True

    keywords_lower = keywords.lower().strip()
    title_lower = (job.title or "").lower()
    full_text = f"{title_lower} {(job.description or '').lower()}"

    # Strongest signal: exact phrase in the title
    if keywords_lower in title_lower:
        return True

    # Good signal: exact phrase anywhere
    if keywords_lower in full_text:
        return True

    # Weakest signal: only use word-by-word fallback for longer keyword
    # phrases (3+ words), since short 1-2 word phrases are too likely to
    # false-positive on generic terms.
    words = keywords_lower.split()
    if len(words) >= 3:
        return all(word in full_text for word in words)

    return False


def _matches_location(job, location):
    """
    Client-side location relevance check, applied uniformly across all
    sources. A job only passes if its own location field actually mentions
    the searched-for place (e.g. "Lahore") — broad remote-region labels like
    "Europe, UK, Germany" don't count as a match just because they're vague.
    """
    if not location:
        return True

    job_location_lower = (job.location or "").lower()

    # Split on commas so "Lahore, Pakistan" checks each meaningful part
    # ("lahore", "pakistan") rather than requiring the exact full string.
    location_parts = [p.strip() for p in location.lower().split(",") if p.strip()]
    if not location_parts:
        return True

    return any(part in job_location_lower for part in location_parts)


def search_adzuna(keywords, location="", page=1, results_per_page=20):
    """
    Search jobs using the Adzuna API.
    Docs: https://developer.adzuna.com/docs/search
    Requires ADZUNA_APP_ID and ADZUNA_APP_KEY in settings/.env
    """
    if not settings.ADZUNA_APP_ID or not settings.ADZUNA_APP_KEY:
        return []

    country = settings.ADZUNA_COUNTRY
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"

    params = {
        "app_id": settings.ADZUNA_APP_ID,
        "app_key": settings.ADZUNA_APP_KEY,
        "results_per_page": results_per_page,
        "what": keywords,
        "content-type": "application/json",
    }
    if location:
        params["where"] = location

    try:
        response = requests.get(url, params=params, timeout=8)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data.get("results", []):
        salary = None
        if job.get("salary_min") or job.get("salary_max"):
            salary = f"{job.get('salary_min', '?'):.0f} - {job.get('salary_max', '?'):.0f}"

        result = JobResult(
            title=job.get("title", "Untitled role"),
            company=job.get("company", {}).get("display_name", "Unknown company"),
            location=job.get("location", {}).get("display_name", location or "Not specified"),
            url=job.get("redirect_url", "#"),
            source="Adzuna",
            salary=salary,
            description=job.get("description", ""),
        )
        if _matches_keywords(result, keywords) and _matches_location(result, location):
            results.append(result)
    return results


def search_remotive(keywords, location=""):
    """
    Search jobs using the Remotive API (free, no key required).
    Docs: https://remotive.com/api-documentation
    Note: Remotive is remote-jobs only, so most listings say "Worldwide" or
    a broad region rather than a specific city. If a location is specified,
    only listings that actually mention it will pass the filter — this means
    Remotive may return few or no results for a location-specific search,
    which is expected given its remote-only catalog.
    """
    url = "https://remotive.com/api/remote-jobs"
    params = {"search": keywords}

    try:
        response = requests.get(url, params=params, timeout=8)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data.get("jobs", []):
        result = JobResult(
            title=job.get("title", "Untitled role"),
            company=job.get("company_name", "Unknown company"),
            location=job.get("candidate_required_location", "Remote"),
            url=job.get("url", "#"),
            source="Remotive",
            salary=job.get("salary") or None,
            description=job.get("description", ""),
        )
        # Remotive's own `search` param isn't always reliable, so we
        # re-check relevance here rather than trusting the API's filtering.
        if _matches_keywords(result, keywords) and _matches_location(result, location):
            results.append(result)
    return results


def search_jsearch(keywords, location=""):
    """
    Search jobs using the JSearch API (via OpenWeb Ninja), which pulls from
    Google for Jobs — covering LinkedIn, Indeed, Glassdoor, and local job
    sites across 190+ countries, including Pakistan.
    Docs: https://www.openwebninja.com/api/jsearch/docs
    Requires JSEARCH_API_KEY in settings/.env (free tier: 200 requests/month).

    Unlike Adzuna/Remotive, JSearch expects the location to be part of the
    query string itself (e.g. "full stack developer in Lahore"), not a
    separate parameter — so we build that combined query here.
    """
    if not settings.JSEARCH_API_KEY:
        return []

    query = f"{keywords} in {location}" if location else keywords

    url = "https://api.openwebninja.com/jsearch/search-v2"
    headers = {"x-api-key": settings.JSEARCH_API_KEY}
    params = {"query": query}
    if settings.JSEARCH_COUNTRY:
        params["country"] = settings.JSEARCH_COUNTRY

    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return []

    results = []
    for job in data.get("data", {}).get("jobs", []):
        salary = None
        if job.get("job_min_salary") or job.get("job_max_salary"):
            period = (job.get("job_salary_period") or "").lower()
            salary = f"{job.get('job_min_salary', '?')} - {job.get('job_max_salary', '?')}"
            if period:
                salary += f" /{period}"

        result = JobResult(
            title=job.get("job_title", "Untitled role"),
            company=job.get("employer_name", "Unknown company"),
            location=job.get("job_location") or "Not specified",
            url=job.get("job_apply_link", "#"),
            source="JSearch",
            salary=salary,
            description=job.get("job_description", ""),
        )
        # JSearch's own query already includes the location as part of the
        # search string, but we still re-check here for consistency with
        # the other sources and to guard against loosely-matched results.
        if _matches_keywords(result, keywords) and _matches_location(result, location):
            results.append(result)
    return results


def search_jobs(keywords, location=""):
    """
    Aggregate results from all available sources.
    If one API fails or isn't configured, the others still return results.
    """
    results = []
    results.extend(search_adzuna(keywords, location))
    results.extend(search_remotive(keywords, location))
    results.extend(search_jsearch(keywords, location))
    return results