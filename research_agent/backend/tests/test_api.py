"""
API endpoint tests.
Covers the full HTTP layer: status codes, response shapes, error handling,
request ID propagation, and state-machine enforcement.
"""
import pytest


# ── Health ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_readiness(client):
    resp = await client.get("/ready")
    assert resp.status_code in (200, 503)
    data = resp.json()
    assert data["status"] in ("ready", "degraded")


# ── Request ID propagation ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_request_id_generated(client):
    """Every response must carry an X-Request-ID header."""
    resp = await client.get("/health")
    assert "x-request-id" in resp.headers


@pytest.mark.asyncio
async def test_request_id_echoed(client):
    """If client sends X-Request-ID, the same value is echoed back."""
    custom_id = "my-trace-id-123"
    resp = await client.get("/health", headers={"X-Request-ID": custom_id})
    assert resp.headers.get("x-request-id") == custom_id


# ── Create project ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_project(client):
    resp = await client.post(
        "/api/v1/research",
        json={"title": "AI Safety Research", "description": "Testing AI safety."},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "AI Safety Research"
    assert "id" in data
    assert data["status"] == "active"


@pytest.mark.asyncio
async def test_create_project_missing_title(client):
    """Missing required field returns 422 with our error envelope."""
    resp = await client.post("/api/v1/research", json={"description": "No title"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert "request_id" in body["error"]


# ── List projects ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_projects_empty(client):
    resp = await client.get("/api/v1/research")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_projects(client):
    await client.post("/api/v1/research", json={"title": "Project A"})
    await client.post("/api/v1/research", json={"title": "Project B"})
    resp = await client.get("/api/v1/research")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


# ── Get project ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_project(client):
    created = (await client.post("/api/v1/research", json={"title": "My Project"})).json()
    resp = await client.get(f"/api/v1/research/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]


@pytest.mark.asyncio
async def test_get_project_not_found(client):
    resp = await client.get("/api/v1/research/nonexistent-id")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "not_found"


# ── Create run ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_run(client):
    project = (await client.post("/api/v1/research", json={"title": "Test"})).json()
    resp = await client.post(
        f"/api/v1/research/{project['id']}/runs",
        json={"query": "What is the impact of LLMs on scientific research?"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "pending"
    assert data["query"] == "What is the impact of LLMs on scientific research?"
    assert data["project_id"] == project["id"]


@pytest.mark.asyncio
async def test_create_run_project_not_found(client):
    resp = await client.post(
        "/api/v1/research/bad-project-id/runs",
        json={"query": "test query"},
    )
    assert resp.status_code == 404


# ── Start run (state machine) ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_run_transitions_to_planning(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs",
            json={"query": "test query"},
        )
    ).json()

    resp = await client.post(
        f"/api/v1/research/{project['id']}/runs/{run['id']}/start"
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "planning"


@pytest.mark.asyncio
async def test_start_run_already_active_returns_409(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()

    # First start succeeds
    await client.post(f"/api/v1/research/{project['id']}/runs/{run['id']}/start")
    # Second start should fail with 409
    resp = await client.post(
        f"/api/v1/research/{project['id']}/runs/{run['id']}/start"
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"


# ── Sub-resource endpoints ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_sources_empty(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()
    resp = await client.get(f"/api/v1/research/{project['id']}/runs/{run['id']}/sources")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_claims_empty(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()
    resp = await client.get(f"/api/v1/research/{project['id']}/runs/{run['id']}/claims")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_get_report_not_found(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()
    resp = await client.get(f"/api/v1/research/{project['id']}/runs/{run['id']}/report")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_get_run_status(client):
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()
    resp = await client.get(
        f"/api/v1/research/{project['id']}/runs/{run['id']}/status"
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == run["id"]


@pytest.mark.asyncio
async def test_events_sse_response(client):
    """Events endpoint returns text/event-stream content type."""
    project = (await client.post("/api/v1/research", json={"title": "P"})).json()
    run = (
        await client.post(
            f"/api/v1/research/{project['id']}/runs", json={"query": "q"}
        )
    ).json()
    resp = await client.get(
        f"/api/v1/research/{project['id']}/runs/{run['id']}/events"
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    # Empty run has no events, just the [DONE] sentinel
    assert "[DONE]" in resp.text


# ── Error envelope shape ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_error_envelope_has_required_fields(client):
    resp = await client.get("/api/v1/research/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert "error" in body
    error = body["error"]
    assert "code" in error
    assert "message" in error
