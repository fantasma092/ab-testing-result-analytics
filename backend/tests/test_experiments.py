import io
import os

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def _get_test_csv():
    with open(os.path.join(FIXTURES_DIR, "test_data.csv"), "rb") as f:
        return f.read()


def _upload_csv(client, headers, csv_bytes=None, filename="test.csv", **form_fields):
    if csv_bytes is None:
        csv_bytes = _get_test_csv()
    defaults = {
        "name": "Test Experiment",
        "metric_name": "revenue",
        "group_column": "group",
    }
    defaults.update(form_fields)
    return client.post(
        "/experiments/upload-csv",
        headers=headers,
        files={"file": (filename, io.BytesIO(csv_bytes), "text/csv")},
        data=defaults,
    )


# ─── CSV Upload ───────────────────────────────────────────────


def test_upload_csv_success(client, auth_headers):
    resp = _upload_csv(client, auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Test Experiment"
    assert data["metric_name"] == "revenue"
    assert data["group_column"] == "group"
    assert data["input_mode"] == "csv"
    assert data["row_count"] == 10


def test_upload_non_csv_rejected(client, auth_headers):
    resp = _upload_csv(client, auth_headers, filename="data.txt")
    assert resp.status_code == 400
    assert "CSV" in resp.json()["detail"]


def test_upload_empty_csv(client, auth_headers):
    resp = _upload_csv(client, auth_headers, csv_bytes=b"")
    assert resp.status_code == 400


def test_upload_missing_column(client, auth_headers):
    resp = _upload_csv(client, auth_headers, metric_name="nonexistent")
    assert resp.status_code == 400
    assert "не найдена" in resp.json()["detail"]


def test_upload_requires_auth(client):
    resp = client.post(
        "/experiments/upload-csv",
        files={"file": ("test.csv", io.BytesIO(b"a,b\n1,2"), "text/csv")},
        data={"name": "x", "metric_name": "a", "group_column": "b"},
    )
    assert resp.status_code == 401


# ─── Detect Columns ──────────────────────────────────────────


def test_detect_columns(client, auth_headers):
    csv_bytes = _get_test_csv()
    resp = client.post(
        "/experiments/detect-columns",
        headers=auth_headers,
        files={"file": ("test.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "group" in data["columns"]
    assert data["suggested_group"] == "group"
    assert data["suggested_metric"] is not None


# ─── Manual Input ─────────────────────────────────────────────


def test_manual_proportion(client, auth_headers):
    resp = client.post(
        "/experiments/manual",
        headers=auth_headers,
        json={
            "name": "Conversion Test",
            "metric_type": "proportion",
            "proportions": {
                "control_size": 5000,
                "control_conversions": 250,
                "treatment_size": 5000,
                "treatment_conversions": 310,
            },
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["input_mode"] == "manual"
    assert data["name"] == "Conversion Test"


def test_manual_continuous(client, auth_headers):
    resp = client.post(
        "/experiments/manual",
        headers=auth_headers,
        json={
            "name": "Revenue Test",
            "metric_type": "continuous",
            "continuous": {
                "control_size": 1000,
                "control_mean": 120.5,
                "control_std": 45.3,
                "treatment_size": 1000,
                "treatment_mean": 135.2,
                "treatment_std": 48.1,
            },
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["input_mode"] == "manual"


def test_manual_missing_data(client, auth_headers):
    resp = client.post(
        "/experiments/manual",
        headers=auth_headers,
        json={
            "name": "Bad Test",
            "metric_type": "proportion",
            # missing proportions
        },
    )
    assert resp.status_code == 400


# ─── List / Get / Delete ─────────────────────────────────────


def test_list_experiments(client, auth_headers):
    _upload_csv(client, auth_headers, name="Exp 1")
    _upload_csv(client, auth_headers, name="Exp 2")
    resp = client.get("/experiments/", headers=auth_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_get_experiment(client, auth_headers):
    upload_resp = _upload_csv(client, auth_headers)
    exp_id = upload_resp.json()["id"]
    resp = client.get(f"/experiments/{exp_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == exp_id


def test_get_preview(client, auth_headers):
    upload_resp = _upload_csv(client, auth_headers)
    exp_id = upload_resp.json()["id"]
    resp = client.get(f"/experiments/{exp_id}/preview", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "columns" in data
    assert "rows" in data
    assert data["total_rows"] == 10


def test_delete_experiment(client, auth_headers):
    upload_resp = _upload_csv(client, auth_headers)
    exp_id = upload_resp.json()["id"]
    resp = client.delete(f"/experiments/{exp_id}", headers=auth_headers)
    assert resp.status_code == 204
    # Verify deleted
    resp = client.get(f"/experiments/{exp_id}", headers=auth_headers)
    assert resp.status_code == 404


def test_experiment_isolation(client, auth_headers):
    """User A cannot see User B's experiments."""
    _upload_csv(client, auth_headers, name="User A Exp")

    # Register and login as user B
    client.post("/auth/register", json={"email": "b@example.com", "password": "pass123456"})
    login_resp = client.post("/auth/login", json={"email": "b@example.com", "password": "pass123456"})
    token_b = login_resp.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    resp = client.get("/experiments/", headers=headers_b)
    assert resp.status_code == 200
    assert len(resp.json()) == 0
