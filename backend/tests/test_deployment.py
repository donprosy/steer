import pytest
from flask import request

from app import create_app


def _set_production_environment(monkeypatch, database_url):
    settings = {
        "APP_ENV": "production",
        "SECRET_KEY": "test-production-secret-key-that-is-long-enough",
        "DATABASE_URL": database_url,
        "AUTH_EMAIL_MODE": "resend",
        "RESEND_API_KEY": "test-resend-key",
        "AUTH_EMAIL_FROM": "STEER <noreply@steer.com.ng>",
        "MAIL_DEFAULT_SENDER": "",
        "MAIL_FROM": "",
        "MAIL_SERVER": "",
        "MAIL_USERNAME": "",
        "MAIL_PASSWORD": "",
        "MAIL_USE_TLS": "1",
        "MAIL_USE_SSL": "0",
        "PUBLIC_APP_URL": "https://www.steer.com.ng",
        "RATELIMIT_STORAGE_URI": "redis://localhost:6379/0",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)


def test_health_endpoint_returns_process_status(client):
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.get_json()["status"] == "healthy"


def test_production_rejects_sqlite_database(monkeypatch):
    _set_production_environment(monkeypatch, "sqlite:///local.db")

    with pytest.raises(RuntimeError, match="Production requires a PostgreSQL DATABASE_URL"):
        create_app()


def test_production_normalizes_postgresql_urls_for_psycopg(monkeypatch):
    _set_production_environment(
        monkeypatch,
        "postgresql://db-user:db-password@db.example.test/steer",
    )

    app = create_app()

    assert app.config["SQLALCHEMY_DATABASE_URI"].startswith(
        "postgresql+psycopg://"
    )
    assert app.config["AUTH_COOKIE_NAME"] == "__Host-dpbm_auth"
    assert app.config["AUTH_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_SECURE"] is True


def test_production_requires_resend_email_mode(monkeypatch):
    _set_production_environment(
        monkeypatch, "postgresql://db-user:db-password@db.example.test/steer"
    )
    monkeypatch.setenv("AUTH_EMAIL_MODE", "smtp")

    with pytest.raises(RuntimeError, match="Production authentication email must use Resend"):
        create_app()


def test_production_requires_verified_domain_sender(monkeypatch):
    _set_production_environment(
        monkeypatch, "postgresql://db-user:db-password@db.example.test/steer"
    )
    monkeypatch.setenv("AUTH_EMAIL_FROM", "STEER <noreply@example.test>")

    with pytest.raises(RuntimeError, match="verified steer.com.ng domain"):
        create_app()


def test_production_requires_resend_api_key(monkeypatch):
    _set_production_environment(
        monkeypatch, "postgresql://db-user:db-password@db.example.test/steer"
    )
    monkeypatch.delenv("RESEND_API_KEY")

    with pytest.raises(
        RuntimeError,
        match="requires RESEND_API_KEY and AUTH_EMAIL_FROM",
    ):
        create_app()


def test_proxy_headers_are_used_only_when_hops_are_configured():
    app = create_app(
        {
            "APP_ENV": "testing",
            "SECRET_KEY": "test-secret-key-that-is-at-least-32-bytes",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "TESTING": True,
            "AUTH_EMAIL_MODE": "resend",
            "RATELIMIT_ENABLED": False,
            "PROXY_FIX_X_FOR": 1,
            "PROXY_FIX_X_PROTO": 1,
            "PROXY_FIX_X_HOST": 1,
        }
    )

    @app.get("/test-proxy-context")
    def proxy_context():
        return {
            "host": request.host,
            "remote_addr": request.remote_addr,
            "scheme": request.scheme,
        }

    response = app.test_client().get(
        "/test-proxy-context",
        headers={
            "X-Forwarded-For": "203.0.113.9",
            "X-Forwarded-Host": "www.steer.com.ng",
            "X-Forwarded-Proto": "https",
        },
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "host": "www.steer.com.ng",
        "remote_addr": "203.0.113.9",
        "scheme": "https",
    }
