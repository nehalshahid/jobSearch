from django.shortcuts import render
from .services import search_jobs


def search_view(request):
    """
    Renders the search form, and if a query was submitted,
    fetches and displays job results from external APIs.
    """
    keywords = request.GET.get("keywords", "").strip()
    location = request.GET.get("location", "").strip()
    results = []
    searched = False

    if keywords:
        searched = True
        results = search_jobs(keywords, location)

    context = {
        "keywords": keywords,
        "location": location,
        "results": results,
        "searched": searched,
        "result_count": len(results),
    }
    return render(request, "jobs/search.html", context)
