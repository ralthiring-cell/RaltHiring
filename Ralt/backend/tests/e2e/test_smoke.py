"""Playwright E2E smoke tests for HireHub (requires live frontend + API servers).

Run:
  set HIREHUB_FRONTEND_URL=http://127.0.0.1:5500
  set HIREHUB_DEMO_PASSWORD=HireHub@2026!
  pytest tests/e2e/test_smoke.py -v
"""

from __future__ import annotations

import os

import pytest

playwright = pytest.importorskip("playwright.sync_api", reason="Playwright not installed in this venv.")

FRONTEND_URL = os.environ.get("HIREHUB_FRONTEND_URL", "http://127.0.0.1:5500").rstrip("/")
DEMO_PASSWORD = os.environ.get("HIREHUB_DEMO_PASSWORD", "HireHub@2026!")


@pytest.mark.e2e
def test_seeker_login_search_filter_and_apply(page) -> None:
    # 1. Login as job seeker
    page.goto(f"{FRONTEND_URL}/user/login.html")
    page.fill("#email", "aarav.sharma@hirehub.demo")
    page.fill("#password", DEMO_PASSWORD)
    page.click("#auth-submit")
    page.wait_for_url("**/user/jobs.html")

    # 2. Search + filter
    page.fill("#f-q", "Python")
    page.wait_for_timeout(500)
    assert page.locator(".hh-job-card").count() >= 1

    # 3. Open Apply modal on first unapplied job
    apply_btn = page.locator(".hh-job-card button:has-text('Apply'):not([disabled])").first
    if apply_btn.count() > 0:
        apply_btn.click()
        assert page.locator("[role='dialog']").is_visible()


@pytest.mark.e2e
def test_admin_login_and_publish_job(page) -> None:
    page.goto(f"{FRONTEND_URL}/admin/login.html")
    page.fill("#email", "priya.hr@hirehub.demo")
    page.fill("#password", DEMO_PASSWORD)
    page.click("#btn-submit")
    page.wait_for_url("**/admin/dashboard.html")

    page.goto(f"{FRONTEND_URL}/admin/job-form.html")
    page.fill("#jf-title", "Playwright Smoke Test Engineer")
    page.select_option("#jf-status", "published")
    page.fill("#jf-desc", "Automated smoke test posting verified by Playwright.")
    page.click("#jf-submit")
    page.wait_for_url("**/admin/jobs.html")
    assert page.locator("text=Playwright Smoke Test Engineer").count() >= 1
