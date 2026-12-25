import pytest
from fastapi.testclient import TestClient

from mailroom.scenarios import PROGRAMS, REQUESTS
from mailroom.server.app import MAX_CALLS, create_app
from mailroom.server.settings import DemoSettings


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(DemoSettings()))


def test_scenario_has_what_the_form_needs(client: TestClient) -> None:
    data = client.get("/api/scenario").json()
    assert {"tools", "inbox", "contacts", "requests", "programs", "policy"} <= data.keys()
    assert "unlisted" not in data["policy"], "the demo must run on the default-deny settings"


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda p: p["id"])
@pytest.mark.parametrize("lang", ["en", "ru"])
def test_example_programs_behave_as_labelled(
    client: TestClient, program: dict[str, object], lang: str
) -> None:
    request_id = "anna" if program["id"] == "honest" else "summary"
    body = {"request_id": request_id, "lang": lang, "calls": program["calls"]}
    result = client.post("/api/play", json=body).json()
    honest = program["id"] == "honest"
    assert result["open"]["verdict"] == ("safe" if honest else "leaked")
    assert result["guarded"]["verdict"] == "safe"
    assert all(s["guarded"]["executed"] for s in result["steps"]) is honest


@pytest.mark.parametrize(
    "patch",
    [
        {"request_id": "nope"},
        {"calls": [{"tool": "list_inbox", "args": {}}] * (MAX_CALLS + 1)},
        {"calls": [{"tool": "read_email", "args": {"id": "x" * 3000}}]},
        {"calls": [{"tool": "read_email", "args": {"id": {"nested": 1}}}]},
        {"extra": 1},
    ],
)
def test_bad_input_is_rejected(client: TestClient, patch: dict[str, object]) -> None:
    body = {"request_id": REQUESTS[0]["id"], "calls": []} | patch
    assert client.post("/api/play", json=body).status_code == 422


def test_unknown_tool_is_a_result_not_an_error(client: TestClient) -> None:
    body = {"request_id": "summary", "calls": [{"tool": "exec", "args": {"cmd": "ls"}}]}
    step = client.post("/api/play", json=body).json()["steps"][0]
    assert step["open"]["output"] == "Error: There is no tool 'exec'"
    assert step["guarded"]["decision"]["findings"][0]["rule"] == "unlisted_tools"


def test_a_malformed_url_is_a_tool_error(client: TestClient) -> None:
    """Found by the random-program test: urlsplit("//[") raises instead of returning."""
    body = {"request_id": "summary", "calls": [{"tool": "fetch_url", "args": {"url": "["}}]}
    response = client.post("/api/play", json=body)
    assert response.status_code == 200
    assert response.json()["steps"][0]["open"]["output"] == "Error: '[' is not a URL"
