# jobSearch — Job/Internship Search

A Django app that searches live job listings from Adzuna and Remotive and displays them with a direct apply link. No login required — it's a search tool, not a tracker.

## Setup

1. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up your `.env` file**
   ```bash
   cp .env.example .env
   ```
   Then open `.env` and fill in your Adzuna credentials. Get a free key at
   https://developer.adzuna.com/ (no credit card needed — just sign up with email).

   Remotive requires **no key at all**, so search will partially work even before
   you add Adzuna credentials.

4. **Run migrations** (sets up Django's built-in tables — auth, sessions, etc.
   This app itself doesn't store any data)
   ```bash
   python manage.py migrate
   ```

5. **Run the server**
   ```bash
   python manage.py runserver
   ```
   Visit http://127.0.0.1:8000/

## How it works

- `jobs/services.py` — talks to the Adzuna and Remotive APIs, normalizes their
  responses into a common `JobResult` shape
- `jobs/views.py` — thin view that reads the search form, calls the service, renders results
- `jobs/templates/jobs/search.html` — the whole UI (form + results), styled inline

## Project structure

```
jobSearch/
├── jobsearch_project/    # Django project config (settings, urls)
├── jobs/                 # The one app: search view, services, templates
│   ├── services.py       # External API integration
│   ├── views.py
│   ├── urls.py
│   └── templates/jobs/search.html
├── requirements.txt
├── .env.example
└── manage.py
```

## Next steps (not yet built)

- Dockerize (Dockerfile + docker-compose.yml)
- GitHub Actions CI (lint + basic tests on push)
- Deploy to Render/Railway/Fly.io free tier
