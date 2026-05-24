def test_health(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_register_success(client):
    resp = client.post("/auth/register", json={
        "email": "new@example.com",
        "password": "pass123456",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "new@example.com"
    assert "id" in data
    assert "created_at" in data


def test_register_duplicate_email(client, registered_user):
    resp = client.post("/auth/register", json=registered_user)
    assert resp.status_code == 400
    assert "already registered" in resp.json()["detail"]


def test_register_short_password(client):
    resp = client.post("/auth/register", json={
        "email": "short@example.com",
        "password": "123",
    })
    assert resp.status_code == 422  # validation error


def test_register_invalid_email(client):
    resp = client.post("/auth/register", json={
        "email": "not-an-email",
        "password": "pass123456",
    })
    assert resp.status_code == 422


def test_login_success(client, registered_user):
    resp = client.post("/auth/login", json=registered_user)
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password(client, registered_user):
    resp = client.post("/auth/login", json={
        "email": registered_user["email"],
        "password": "wrongpassword",
    })
    assert resp.status_code == 401


def test_login_nonexistent_email(client):
    resp = client.post("/auth/login", json={
        "email": "nobody@example.com",
        "password": "pass123456",
    })
    assert resp.status_code == 401


def test_me_authenticated(client, auth_headers):
    resp = client.get("/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "test@example.com"
    assert "id" in data


def test_me_no_token(client):
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_me_invalid_token(client):
    resp = client.get("/auth/me", headers={"Authorization": "Bearer invalid-token"})
    assert resp.status_code == 401
