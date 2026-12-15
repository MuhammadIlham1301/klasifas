"""Konfigurasi pytest bersama."""
import pytest

from app.routes.auth import login_account_limiter, login_ip_limiter
from app.routes.report import report_limiter


@pytest.fixture(autouse=True)
def reset_login_limiter():
    """Isolasi rate limiter login antar pengujian."""
    login_account_limiter.reset()
    login_ip_limiter.reset()
    yield
    login_account_limiter.reset()
    login_ip_limiter.reset()


@pytest.fixture(autouse=True)
def reset_report_limiter():
    """Isolasi rate limiter laporan antar pengujian."""
    report_limiter.reset()
    yield
    report_limiter.reset()
