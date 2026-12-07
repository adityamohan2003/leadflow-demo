import pytest

from leadflow import config, create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SMTP_HOST", "")
    monkeypatch.setattr(config, "DASHBOARD_PASSWORD", "pw")
    monkeypatch.setattr(config, "SALES_EMAIL", "sales@example.com")
    app = create_app({"TESTING": True})
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in(client):
    client.post("/login", data={"password": "pw"})
    with client.session_transaction() as s:
        token = s["csrf"] if "csrf" in s else None
    if token is None:
        client.get("/dashboard")
        with client.session_transaction() as s:
            token = s["csrf"]
    client.csrf = token
    return client
