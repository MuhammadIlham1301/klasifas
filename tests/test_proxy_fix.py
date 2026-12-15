"""Pengujian konfigurasi TRUSTED_PROXIES_COUNT dan pemasangan ProxyFix di create_app."""
import pytest

import app.config as config_module

from app.utils.rate_limiter import get_client_ip


@pytest.fixture()
def restore_trusted_proxies():
    original = config_module.TestingConfig.TRUSTED_PROXIES_COUNT
    yield
    config_module.TestingConfig.TRUSTED_PROXIES_COUNT = original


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
    config_module.TestingConfig.TRUSTED_PROXIES_COUNT = 1

    from app import create_app

    app = create_app("testing")

    assert _request_probe(_probe_client(app)) == "203.0.113.195"


def test_create_app_skips_proxyfix_when_trusted_proxies_zero(
    monkeypatch, restore_trusted_proxies
):
    """Tanpa proxy tepercaya, header X-Forwarded-For mentah tidak dipercaya."""
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    config_module.TestingConfig.TRUSTED_PROXIES_COUNT = 0

    from app import create_app

    app = create_app("testing")

    assert _request_probe(_probe_client(app)) == "10.0.0.2"


def _make_request(*, remote_addr="127.0.0.1", headers=None):
    from flask import Request
    from werkzeug.test import EnvironBuilder

    env = EnvironBuilder(
        environ_base={"REMOTE_ADDR": remote_addr},
        headers=headers or {},
    ).get_environ()
    return Request(env)


def test_get_client_ip_prefers_valid_x_real_ip():
    req = _make_request(
        remote_addr="10.0.0.2",
        headers={"X-Real-IP": "203.0.113.7"},
    )
    assert get_client_ip(req) == "203.0.113.7"


def test_get_client_ip_invalid_x_real_ip_falls_back_to_remote_addr():
    req = _make_request(
        remote_addr="10.0.0.2",
        headers={"X-Real-IP": "not-an-ip"},
    )
    assert get_client_ip(req) == "10.0.0.2"


def test_get_client_ip_empty_headers_fall_back_to_remote_addr():
    req = _make_request(
        remote_addr="10.0.0.2",
        headers={"X-Real-IP": "   "},
    )
    assert get_client_ip(req) == "10.0.0.2"


def test_get_client_ip_invalid_remote_addr_falls_back_to_loopback():
    req = _make_request(remote_addr="bukan-ip", headers={})
    assert get_client_ip(req) == "127.0.0.1"


def test_get_client_ip_ignores_x_forwarded_for():
    req = _make_request(
        remote_addr="10.0.0.2",
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    assert get_client_ip(req) == "10.0.0.2"
