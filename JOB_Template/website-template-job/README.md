# CareerBridge — Job Portal Website Template

A complete **31-page static website template** split from a single-file SPA. Every page is a real, standalone HTML file that shares one stylesheet and one JavaScript file, so the whole site keeps the original CareerBridge theme.

Open **`index.html`** in a browser to start.

---

## Project structure

```
website-template-job/
├── index.html                     # Homepage
├── jobs.html                      # Job listing
├── job-details.html               # Job details
├── advanced-search.html           # Advanced job search
├── companies.html                 # Company listing
├── company-profile.html           # Company profile
├── about.html
├── contact.html
├── faq.html
├── pricing.html
│
├── login.html                     # Auth pages
├── register.html
├── register-candidate.html
├── register-employer.html
├── forgot-password.html
├── reset-password.html
│
├── candidate-dashboard.html       # Candidate dashboard
├── candidate-profile.html
├── candidate-edit-profile.html
├── candidate-applications.html
├── candidate-saved-jobs.html
├── candidate-recommended-jobs.html
├── candidate-resume.html
├── candidate-notifications.html
│
├── employer-dashboard.html        # Employer dashboard
├── employer-company-profile.html
├── employer-post-job.html
├── employer-manage-jobs.html
├── employer-applicants.html
├── employer-applicant-details.html
├── employer-edit-job.html
│
└── assets/
    ├── css/
    │   └── style.css              # All shared theme styles
    └── js/
        └── main.js                # Shared interactions + dashboard charts
```

There is no build step and no framework. Each page links:

```html
<link href="assets/css/style.css" rel="stylesheet">
...
<script src="assets/js/main.js"></script>
```

---

## All 31 pages

### Public website (10)
Homepage · Job Listing · Job Details · Advanced Search · Company Listing · Company Profile · About Us · Contact Us · FAQ · Pricing

### Authentication (6)
Login · Registration Selection · Candidate Registration · Employer Registration · Forgot Password · Reset Password

### Candidate dashboard (8)
Dashboard · Candidate Profile · Edit Profile · My Applications · Saved Jobs · Recommended Jobs · Resume Management · Notifications

### Employer dashboard (7)
Dashboard · Company Profile · Post a New Job · Manage Jobs · Applicants · Applicant Details · Edit Posted Job

Every page is listed in the footer under **“Explore All 31 Pages”**.

---

## Footer social icons

The five social buttons sit in a single horizontal row:

```html
<div class="footer-social">
  <a class="social-btn" href="#" aria-label="LinkedIn"><i class="bi bi-linkedin"></i></a>
  ...
</div>
```

`footer-social` is a no-wrap flex row with a gap. Each `.social-btn` is a fixed `38 × 38` circle with a subtle translucent background, centered icon, and hover lift — so the icons never wrap, stretch, or drift out of alignment.

---

## Built-in demo interactions

- Apply modal opened from any **Apply Now** button, with the job title filled in.
- Toast notifications for forms and actions.
- Password show/hide toggle.
- Login role tabs (Candidate / Employer).
- Multi-step candidate registration stepper.
- Dashboard charts (Chart.js) for applications, status and hiring funnel.
- Responsive header, dropdown menus and mobile navigation.

Forms and authentication are **front-end demos only** — connect them to your own backend to store data. Dashboard chart values are sample data in `assets/js/main.js`.

---

## Tech

- Bootstrap 5.3.3
- Bootstrap Icons 1.11.3
- Chart.js 4.4.1 (dashboard pages)
- Google Fonts: Inter + Kaushan Script

All third-party libraries load from CDN, so no `npm install` is required.
