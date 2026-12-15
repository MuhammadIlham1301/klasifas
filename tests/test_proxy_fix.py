"""Pengujian konfigurasi TRUSTED_PROXIES_COUNT dan pemasangan ProxyFix di create_app."""
import pytest

from app.config import TestingConfig
from app.utils.rate_limiter import get_client_ip


@pytest.fixture()
def restore_trusted_proxies():
    original = TestingConfig.TRUSTED_PROXIES_COUNT
    yield
    TestingConfig.TRUSTED_PROXIES_COUNT = original


def _probe_client(app):
    """Tambahkan endpoint probe yang mengembalikan IP klien efektif."""
    def probe():
        from flask import request

        return get_client_ip(request)

    app.add_url_rule("/_ip-probe", "ip_probe", probe)
    return app.test_client()


def _request_probe(client):
    return client.get(
        "/_ip-probe",
        environ_base={"REMOTE_ADDR": "10.0.0.2"},
        headers={"X-Forwarded-For": "203.0.113.195"},
    ).get_data(as_text=True)


def test_create_app_installs_proxyfix_when_trusted_proxies_positive(
    monkeypatch, restore_trusted_proxies
):
    """create_app memasang ProxyFix saat TRUSTED_PROXIES_COUNT=1 (satu hop Railway)."""
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    TestingConfig.TRUSTED_PROXIES_COUNT = 1

    from app import create_app

    app = create_app("testing")

    assert _request_probe(_probe_client(app)) == "203.0.113.195"


def test_create_app_skips_proxyfix_when_trusted_proxies_zero(
    monkeypatch, restore_trusted_proxies
):
    """Tanpa proxy tepercaya, header X-Forwarded-For mentah tidak dipercaya."""
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    TestingConfig.TRUSTED_PROXIES_COUNT = 0

    from app import create_app

    app = create_app("testing")

    assert _request_probe(_probe_client(app)) == "10.0.0.2"
