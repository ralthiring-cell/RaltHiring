# RaltHiring — CareerBridge Job Portal

Django job-portal site built on the `Ralt` project / `jobportal` app. The 31
CareerBridge pages from `../website-template-job` have been converted to Django
templates and integrated here, keeping the original layout, theme, responsive
behaviour and demo interactions.

## Run locally

```powershell
cd "D:\templates\django template\RaltHiring-main\Ralt"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r ..\requirements.txt
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

`python manage.py migrate` is only required if you want to use the existing
`Role` / `User` models or the Django admin at `/admin/`. The page demos do not
need a database.

## Structure

```text
RaltHiring-main/
├── requirements.txt
└── Ralt/
    ├── manage.py
    ├── db.sqlite3                  # existing database, untouched
    ├── Ralt/                       # project package
    │   ├── settings.py             # static files + login redirects added
    │   ├── urls.py                 # includes jobportal.urls
    │   ├── asgi.py / wsgi.py
    ├── jobportal/                  # app
    │   ├── models.py               # Role / User models (unchanged)
    │   ├── views.py                # 31 page views
    │   ├── urls.py                 # careerbridge namespace
    │   └── migrations/
    ├── static/careerbridge/
    │   ├── css/style.css
    │   └── js/main.js
    └── templates/
        ├── base.html               # public shell
        ├── base_auth.html          # auth shell
        ├── base_dashboard.html     # shared dashboard shell
        ├── base_candidate.html     # candidate sidebar + topbar
        ├── base_employer.html      # employer sidebar + topbar
        ├── includes/               # navbar, footer, sidebars, topbars, modals
        ├── public/                 # 10 public pages
        ├── auth/                   # 6 authentication pages
        ├── candidate/              # 8 candidate dashboard pages
        └── employer/               # 7 employer dashboard pages
```

The original skeleton files (`templates/index.html`, `templates/base/`,
`templates/accounts/`) are left in place for reference but are not used by the
CareerBridge routes.

## Routes

All names are in the `careerbridge` namespace (e.g. `careerbridge:home`).

| Section | Example URL names |
|---|---|
| Public | `home`, `jobs`, `job_details`, `advanced_search`, `companies`, `company_profile`, `about`, `contact`, `faq`, `pricing` |
| Auth | `login`, `register`, `register_candidate`, `register_employer`, `forgot_password`, `reset_password` |
| Candidate | `candidate_dashboard`, `candidate_profile`, `candidate_edit_profile`, `candidate_applications`, `candidate_saved_jobs`, `candidate_recommended_jobs`, `candidate_resume`, `candidate_notifications` |
| Employer | `employer_dashboard`, `employer_company_profile`, `employer_post_job`, `employer_manage_jobs`, `employer_applicants`, `employer_applicant_details`, `employer_edit_job` |

The old `careerbridge:index` name is kept as an alias of the home page for
backward compatibility with the original skeleton URLconf.

## Notes

- Static files are served through `STATICFILES_DIRS = [BASE_DIR / "static"]`;
  `STATIC_URL` is `/static/`, `STATIC_ROOT` is `staticfiles/`.
- `main.js` redirects the demo search to `window.CB_URLS.jobs` (provided in
  `templates/includes/scripts.html`) instead of a hard-coded `jobs.html`.
- Forms are still front-end demos; add `{% csrf_token %}`, POST handling and
  your own models/forms when wiring a real backend.
- Dashboard charts (Chart.js), apply modal, toasts, password toggle, stepper and
  sidebar active states work exactly as in the original static pages.
