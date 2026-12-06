# CareerBridge — Django Templates

Complete Django conversion of all 31 CareerBridge static pages from
`../website-template-job`. The original HTML files were not modified.

The converted site keeps the original layout, Bootstrap theme, CSS, inline SVG
artwork, demo interactions, dashboard charts, modals, toasts and responsive
behaviour. Pages now share Django base templates and reusable includes.

> Note: a `RaltHiring-main` project was not present anywhere in the workspace,
> so this folder follows standard Django project conventions and the URL/app
> structure used by the existing `Job_Portal` project in this workspace.

---

## Quick start

```powershell
cd "D:\templates\django template\website-template-job\django-templates"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

`python manage.py migrate` is only needed if you want to use the Django admin
at `/admin/`. The page demos do not require a database.

---

## Project structure

```text
django-templates/
├── manage.py
├── requirements.txt
├── careerbridge_project/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── pages/
│   ├── urls.py
│   ├── views.py
│   └── apps.py
├── static/
│   └── careerbridge/
│       ├── css/style.css
│       └── js/main.js
└── templates/
    ├── base.html                  # Public website shell
    ├── base_auth.html             # Authentication shell (no navbar/footer)
    ├── base_dashboard.html        # Shared dashboard shell
    ├── base_candidate.html        # Candidate sidebar + topbar
    ├── base_employer.html         # Employer sidebar + topbar
    ├── includes/
    │   ├── navbar.html
    │   ├── footer.html
    │   ├── sidebar_candidate.html
    │   ├── sidebar_employer.html
    │   ├── topbar_candidate.html
    │   ├── topbar_employer.html
    │   ├── apply_modal.html
    │   ├── generic_modal.html
    │   ├── toast.html
    │   └── scripts.html
    ├── public/                    # 10 public pages
    ├── auth/                      # 6 authentication pages
    ├── candidate/                 # 8 candidate dashboard pages
    └── employer/                  # 7 employer dashboard pages
```

### Inheritance

```text
base.html
├── includes/navbar.html
├── includes/footer.html
├── includes/toast.html
├── includes/apply_modal.html
├── includes/generic_modal.html
├── includes/scripts.html
└── public/*.html

base_auth.html
├── includes/toast.html
├── includes/scripts.html
└── auth/*.html

base_dashboard.html
├── base_candidate.html
│   ├── includes/sidebar_candidate.html
│   ├── includes/topbar_candidate.html
│   └── candidate/*.html
└── base_employer.html
    ├── includes/sidebar_employer.html
    ├── includes/topbar_employer.html
    └── employer/*.html
```

The sidebar highlights the current page using `active_nav`, which is supplied by
each dashboard view. The topbar title and search placeholder use `dash_title`
and `dash_search`.

---

## Routes

All URL names live in the `careerbridge` namespace.

### Public website

| Page | Template | URL name | URL |
|---|---|---|---|
| Home | `public/home.html` | `careerbridge:home` | `/` |
| Browse Jobs | `public/jobs.html` | `careerbridge:jobs` | `/jobs/` |
| Job Details | `public/job_details.html` | `careerbridge:job_details` | `/job-details/` |
| Advanced Search | `public/advanced_search.html` | `careerbridge:advanced_search` | `/advanced-search/` |
| Companies | `public/companies.html` | `careerbridge:companies` | `/companies/` |
| Company Profile | `public/company_profile.html` | `careerbridge:company_profile` | `/company-profile/` |
| About | `public/about.html` | `careerbridge:about` | `/about/` |
| Contact | `public/contact.html` | `careerbridge:contact` | `/contact/` |
| FAQ | `public/faq.html` | `careerbridge:faq` | `/faq/` |
| Pricing | `public/pricing.html` | `careerbridge:pricing` | `/pricing/` |

### Authentication

| Page | Template | URL name | URL |
|---|---|---|---|
| Login | `auth/login.html` | `careerbridge:login` | `/login/` |
| Registration selection | `auth/register.html` | `careerbridge:register` | `/register/` |
| Candidate registration | `auth/register_candidate.html` | `careerbridge:register_candidate` | `/register/candidate/` |
| Employer registration | `auth/register_employer.html` | `careerbridge:register_employer` | `/register/employer/` |
| Forgot password | `auth/forgot_password.html` | `careerbridge:forgot_password` | `/forgot-password/` |
| Reset password | `auth/reset_password.html` | `careerbridge:reset_password` | `/reset-password/` |

### Candidate dashboard

| Page | Template | URL name | URL |
|---|---|---|---|
| Dashboard | `candidate/dashboard.html` | `careerbridge:candidate_dashboard` | `/candidate/dashboard/` |
| My Profile | `candidate/profile.html` | `careerbridge:candidate_profile` | `/candidate/profile/` |
| Edit Profile | `candidate/edit_profile.html` | `careerbridge:candidate_edit_profile` | `/candidate/profile/edit/` |
| My Applications | `candidate/applications.html` | `careerbridge:candidate_applications` | `/candidate/applications/` |
| Saved Jobs | `candidate/saved_jobs.html` | `careerbridge:candidate_saved_jobs` | `/candidate/saved-jobs/` |
| Recommended Jobs | `candidate/recommended_jobs.html` | `careerbridge:candidate_recommended_jobs` | `/candidate/recommended/` |
| Resume Management | `candidate/resume.html` | `careerbridge:candidate_resume` | `/candidate/resume/` |
| Notifications | `candidate/notifications.html` | `careerbridge:candidate_notifications` | `/candidate/notifications/` |

### Employer dashboard

| Page | Template | URL name | URL |
|---|---|---|---|
| Dashboard | `employer/dashboard.html` | `careerbridge:employer_dashboard` | `/employer/dashboard/` |
| Company Profile | `employer/company_profile.html` | `careerbridge:employer_company_profile` | `/employer/company/` |
| Post a New Job | `employer/post_job.html` | `careerbridge:employer_post_job` | `/employer/post-job/` |
| Manage Posted Jobs | `employer/manage_jobs.html` | `careerbridge:employer_manage_jobs` | `/employer/manage-jobs/` |
| Applicants | `employer/applicants.html` | `careerbridge:employer_applicants` | `/employer/applicants/` |
| Applicant Details | `employer/applicant_details.html` | `careerbridge:employer_applicant_details` | `/employer/applicant-details/` |
| Edit Posted Job | `employer/edit_job.html` | `careerbridge:employer_edit_job` | `/employer/edit-job/` |

---

## Static files

The shared stylesheet and JavaScript were copied into:

```text
static/careerbridge/css/style.css
static/careerbridge/js/main.js
```

Templates reference them with:

```django
{% static 'careerbridge/css/style.css' %}
{% static 'careerbridge/js/main.js' %}
```

The only JavaScript change is that the demo search redirect now uses the Django
URL exposed through `window.CB_URLS.jobs` instead of hard-coding `jobs.html`:

```js
window.location.href = (window.CB_URLS && window.CB_URLS.jobs) || 'jobs.html';
```

Bootstrap 5.3.3, Bootstrap Icons, Chart.js and Google Fonts remain CDN-loaded,
matching the original pages.

---

## Integrating into an existing Django project

1. Copy `templates/` into the project's templates directory.
2. Copy `static/careerbridge/` into the project's static directory.
3. Add the `pages` app (or copy its views/URLs into an existing app).
4. Include `pages.urls` from the project URLconf.
5. Keep the `careerbridge` URL namespace, or rename it and update the `{% url %}`
   tags with a search-and-replace.
6. Make sure `STATICFILES_DIRS` includes the folder containing
   `careerbridge/css/style.css`.

If you already have Django views with dynamic data, replace the demo content in
the relevant child template blocks; the surrounding shells and includes can be
kept as-is.

---

## Demo behaviour

The original front-end demo behaviour is intact:

- Apply modal populated from the clicked job
- Newsletter, contact, login, registration and social-login toasts
- Password visibility toggle and reset-password strength meter
- Login candidate/employer role tabs
- Candidate/employer registration steppers
- Dashboard sidebar active states
- Chart.js line, doughnut, bar and funnel charts
- Bootstrap dropdowns, offcanvas sidebar and responsive navbar

Forms are still front-end demos handled by `main.js`; they are intentionally not
connected to Django POST endpoints. Add your own views, forms and `{% csrf_token %}`
tags when wiring a backend.

---

## Validation performed

- `python manage.py check` passes with no issues.
- All 31 routes return HTTP 200.
- Every rendered page was compared with its original static page:
  - title and `data-page` match,
  - visible text matches,
  - DOM tag sequence matches,
  - all internal `{% url %}` links resolve,
  - no leftover `.html` links or unrendered template tags.
- Browser checks on all 31 routes reported zero console errors.
- Apply modal, login role tabs/password toggle/social toast, registration
  stepper, newsletter toast, search redirect and all dashboard charts were
  exercised successfully.
