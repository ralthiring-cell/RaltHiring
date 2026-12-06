# Online Job Marketplace

A multi-actor Django job-marketplace demo built with Django, SQLite, semantic HTML, CSS and vanilla JS only.

## Run
1. Use Python 3.10+ and install the sole dependency: `pip install -r requirements.txt`
2. `python manage.py migrate --run-syncdb`
3. `python manage.py seed_marketplace`
4. `python manage.py runserver`
5. Open http://127.0.0.1:8000/

Demo accounts (password for all: `DemoPass123!`):
- employer: `employer`
- recruiter: `recruiter`
- candidate: `candidate`
- referrer: `referrer`
- compliance: `compliance`
- platform admin: `platformadmin`

The five actor groups are employer (hiring manager/recruiter), platform (Django admin/platform operations), candidate/referrer, compliance, and trust & safety. Platform admin is a superuser for moderation and administration. The seed creates sample listings and applications.

## Notes
- This is a functional local reference implementation, not a production hiring/compliance system.
- Demo login buttons are intentionally available on the login page; change passwords and disable demo access before deployment.
- Email delivery, external background-check providers, identity verification, and legally binding e-signature integrations are not simulated as real services. Compliance verification is represented by auditable manual approvals.
- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, secure cookies, HTTPS, allowed hosts, database backups, and production-grade operational controls before deployment.
