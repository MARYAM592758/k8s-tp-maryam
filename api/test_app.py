from app import app

def test_health():
    r = app.test_client().get("/api/health")
    assert r.status_code == 500
    assert r.data.startswith(b"ok")
