"""Shared pytest fixtures for HireHub backend tests."""

from __future__ import annotations

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    """Keep LocMemCache isolated between tests (throttles, facets, readiness)."""
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def seeker_user(db) -> User:
    return User.objects.create_user(
        email="seeker@test.hirehub.in",
        password="StrongPassword123",
        full_name="Aarav Seeker",
        role=User.Role.JOB_SEEKER,
        phone="+919876543210",
    )


@pytest.fixture
def second_seeker(db) -> User:
    return User.objects.create_user(
        email="seeker2@test.hirehub.in",
        password="StrongPassword123",
        full_name="Ananya Seeker",
        role=User.Role.JOB_SEEKER,
    )


@pytest.fixture
def recruiter_user(db) -> User:
    return User.objects.create_user(
        email="recruiter@test.hirehub.in",
        password="StrongPassword123",
        full_name="Priya Recruiter",
        role=User.Role.RECRUITER,
    )


@pytest.fixture
def moderator_user(db) -> User:
    return User.objects.create_user(
        email="moderator@test.hirehub.in",
        password="StrongPassword123",
        full_name="Kavya Moderator",
        role=User.Role.MODERATOR,
        is_staff=True,
    )


@pytest.fixture
def super_admin_user(db) -> User:
    return User.objects.create_user(
        email="superadmin@test.hirehub.in",
        password="StrongPassword123",
        full_name="Admin User",
        role=User.Role.SUPER_ADMIN,
        is_staff=True,
        is_superuser=True,
    )
