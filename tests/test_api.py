from fastapi.testclient import TestClient

from penguin.api import create_app


def client(settings) -> TestClient:
    return TestClient(create_app(settings))


def test_health_needs_no_token_and_leaks_nothing(settings):
    response = client(settings).get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "penguin-ai"
    assert str(settings.home) not in response.text


def test_settings_route_is_refused_without_a_token(settings):
    response = client(settings).get("/api/v1/settings")
    assert response.status_code == 401
    assert response.json()["error"] == "Missing or invalid API token."


def test_settings_route_is_refused_with_the_wrong_token(settings):
    response = client(settings).get(
        "/api/v1/settings", headers={"Authorization": "Bearer nope"}
    )
    assert response.status_code == 401


def test_settings_route_answers_the_owner_and_hides_the_token(settings):
    token = settings.api_token()
    response = client(settings).get(
        "/api/v1/settings", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["database_health"]["writable"] is True
    assert token not in response.text


def test_details_route_reports_the_database(settings):
    token = settings.api_token()
    response = client(settings).get(
        "/api/v1/health/details", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert response.json()["database"]["schema_version"] >= 1
