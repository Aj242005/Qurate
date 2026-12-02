from types import SimpleNamespace

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from decorators.auth import authentication_decorator


class ValidToken:
    def verifyToken(self, _token):
        return SimpleNamespace(status=200, anotherValid={"user_id": "deleted-user", "email": "person@example.com"})


def make_client(lookup, workspace_lookup=lambda _id: None):
    app = FastAPI()
    app.state.user_lookup = lookup
    app.state.workspace_lookup = workspace_lookup

    @app.get("/protected")
    @authentication_decorator(ValidToken())
    async def protected(request: Request, verifiedObj):
        return {"user_id": verifiedObj["user_id"], "database": request.state.database_name}

    return TestClient(app)


def test_deleted_account_cannot_use_valid_access_token():
    client = make_client(lambda **_kwargs: {"status": 200, "anotherValid": None})
    response = client.get("/protected", headers={"accesstoken": "old-token"})
    assert response.status_code == 401
    assert "no longer exists" in response.json()["detail"]


def test_lookup_error_fails_closed():
    client = make_client(lambda **_kwargs: {"status": 502, "anotherValid": "database unavailable"})
    assert client.get("/protected", headers={"accesstoken": "old-token"}).status_code == 503


def test_existing_account_can_use_access_token():
    client = make_client(lambda **_kwargs: {"status": 200, "anotherValid": {"user_id": "deleted-user"}})
    response = client.get("/protected", headers={"accesstoken": "new-token"})
    assert response.status_code == 200
    assert response.json() == {"user_id": "deleted-user", "database": "u_person_example_com"}


def test_workspace_header_denies_non_member():
    workspace = {"database": "u_workspace_example", "members": [{"user_id": "someone-else", "role": "owner"}]}
    client = make_client(
        lambda **_kwargs: {"status": 200, "anotherValid": {"user_id": "deleted-user"}},
        lambda _id: workspace,
    )
    response = client.get("/protected", headers={"accesstoken": "token", "x-workspace-id": "a" * 32})
    assert response.status_code == 403


def test_workspace_header_selects_member_database():
    workspace = {"database": "u_workspace_example", "members": [{"user_id": "deleted-user", "role": "member"}]}
    client = make_client(
        lambda **_kwargs: {"status": 200, "anotherValid": {"user_id": "deleted-user"}},
        lambda _id: workspace,
    )
    response = client.get("/protected", headers={"accesstoken": "token", "x-workspace-id": "a" * 32})
    assert response.status_code == 200
    assert response.json()["database"] == "u_workspace_example"
