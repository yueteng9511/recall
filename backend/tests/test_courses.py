def test_course_crud(client):
    assert client.get("/api/courses").json() == []
    r = client.post("/api/courses", json={"name": " 生物 ", "subject": "自然"})
    assert r.status_code == 201
    c = r.json()
    assert c["name"] == "生物" and c["material_count"] == 0 and c["progress"] == 0

    r = client.patch(f"/api/courses/{c['id']}", json={"description": "高一上"})
    assert r.json()["description"] == "高一上" and r.json()["name"] == "生物"

    assert len(client.get("/api/courses").json()) == 1
    assert client.delete(f"/api/courses/{c['id']}").status_code == 204
    r = client.get(f"/api/courses/{c['id']}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_course_validation(client):
    assert client.post("/api/courses", json={"name": ""}).status_code == 422


def test_health_reports_providers(client):
    body = client.get("/api/health").json()
    assert body["llm_configured"] is True and body["llm_providers"][0]["name"] == "fake"
