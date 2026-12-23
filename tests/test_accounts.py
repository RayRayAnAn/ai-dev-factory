from __future__ import annotations


def _register(client, username: str = "account-a", nickname: str = "账号A"):
    response = client.post(
        "/api/accounts/register",
        json={
            "username": username,
            "password": "secret-pass-123",
            "nickname": nickname,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["logged_in"] is True
    assert body["account"]["username"] == username
    return body


def test_register_login_logout_cookie(client):
    registered = _register(client, "acc-owner", "主账号")
    account = registered["account"]
    assert account["nickname"] == "主账号"
    assert account["phone"] is None and account["email"] is None

    me = client.get("/api/accounts/me")
    assert me.status_code == 200
    assert me.json()["account"]["id"] == account["id"]

    client.post("/api/accounts/logout")
    me_after = client.get("/api/accounts/me")
    assert me_after.status_code == 401
    assert me_after.json()["detail"] == "account_login_required"

    login = client.post(
        "/api/accounts/login",
        json={"username": "acc-owner", "password": "secret-pass-123"},
    )
    assert login.status_code == 200
    again = client.get("/api/accounts/me")
    assert again.status_code == 200


def test_register_validation_and_login_failure(client):
    missing_nickname = client.post(
        "/api/accounts/register",
        json={"username": "valid-name", "password": "secret-pass-123"},
    )
    assert missing_nickname.status_code == 422

    bad_username = client.post(
        "/api/accounts/register",
        json={"username": "BAD NAME!", "password": "secret-pass-123", "nickname": "X"},
    )
    assert bad_username.status_code == 422

    created = _register(client, "dup-user", "重复用户")
    duplicate = client.post(
        "/api/accounts/register",
        json={"username": "dup-user", "password": "another-pass", "nickname": "Dup2"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "account_exists"

    wrong = client.post(
        "/api/accounts/login",
        json={"username": "dup-user", "password": "wrong-pass"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "credentials_invalid"

    optional_contact = client.post(
        "/api/accounts/register",
        json={
            "username": "contact-user",
            "password": "secret-pass-123",
            "nickname": "联系人",
            "phone": "+86 13800000000",
            "email": "contact@example.test",
        },
    )
    assert optional_contact.status_code == 201
    account = optional_contact.json()["account"]
    assert account["phone"] == "+86 13800000000"
    assert account["email"] == "contact@example.test"


def test_account_projects_count_and_no_cookie_401(client):
    registered = _register(client, "count-user", "计数用户")
    account_id = registered["account"]["id"]
    count = client.get(f"/api/accounts/{account_id}/projects-count")
    assert count.status_code == 200
    assert count.json()["count"] == 0

    client.post("/api/accounts/logout")
    me = client.get("/api/accounts/me")
    assert me.status_code == 401
