"""Offline proof that POST /estimate loads google-auth and builds a Vertex request.

google.auth is imported at module level on purpose. Pytest collection fails
when the package is missing, so removing it from requirements.txt fails CI
before any network or credential code can run.
"""

from __future__ import annotations

import json
import os
import socket
import sys
from unittest.mock import patch

# litellm GETs its model-cost map from GitHub on first import unless this is set.
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import google.auth
import httpx
from fastapi.testclient import TestClient
from google.auth.credentials import Credentials

import main
from main import app

client = TestClient(app)

_TOKEN = "ya29.offline-test-token"
_auth_calls = {"n": 0, "scopes": None}
_sent = []
_real_httpx_send = httpx.Client.send

_ESTIMATE = {
    "line_items": [
        {"item": "posts", "quantity": 1, "unit_cost": 1.0, "total_cost": 1.0},
    ],
    "labor_hours": 1,
    "total_material_cost": 1,
    "total_labor_cost": 1,
    "grand_total": 2,
    "notes": "offline vertex test",
    "estimated_installation_days": 1,
}

_GEMINI_RESPONSE = {
    "candidates": [
        {
            "content": {
                "role": "model",
                "parts": [{"text": json.dumps(_ESTIMATE)}],
            },
            "finishReason": "STOP",
        }
    ],
    "usageMetadata": {
        "promptTokenCount": 1,
        "candidatesTokenCount": 1,
        "totalTokenCount": 2,
    },
}


class _OfflineCredentials(Credentials):
    """Refresh sets a fake token and does not use the transport."""

    def refresh(self, request):
        assert type(request).__module__ == "google.auth.transport.requests"
        self.token = _TOKEN


def _offline_default(scopes=None, request=None, quota_project_id=None):
    _auth_calls["n"] += 1
    _auth_calls["scopes"] = scopes
    return _OfflineCredentials(), "adc-project-not-used"


def _block_network(*args, **kwargs):
    target = args[-1] if args else kwargs
    raise AssertionError(f"unexpected network call: {target!r}")


def _fake_send(self, request, *args, **kwargs):
    # TestClient uses httpx.Client too. Only the Vertex call should be stubbed.
    if request.url.host == "testserver":
        return _real_httpx_send(self, request, *args, **kwargs)
    _sent.append(request)
    return httpx.Response(200, json=_GEMINI_RESPONSE, request=request)


def test_estimate_vertex_path_loads_google_auth_and_builds_request():
    """Credential load and the Vertex HTTP request both happen with the network closed."""
    assert google.auth.__version__
    _auth_calls["n"] = 0
    _auth_calls["scopes"] = None
    _sent.clear()

    # litellm uses VERTEXAI_LOCATION when vertex_location is omitted. Pass a
    # different value from main so the URL proves /estimate sent the argument.
    passed_location = "europe-west4"
    fallback_location = "europe-west1"
    with (
        patch("google.auth.default", _offline_default),
        patch.object(httpx.Client, "send", _fake_send),
        patch("socket.create_connection", _block_network),
        patch("socket.getaddrinfo", _block_network),
        patch.object(socket.socket, "connect", _block_network),
        patch.object(main, "VERTEXAI_LOCATION", passed_location),
        patch.dict(os.environ, {"VERTEXAI_LOCATION": fallback_location}),
    ):
        response = client.post(
            "/estimate",
            json={
                "length_ft": 100,
                "height_ft": 6,
                "material_type": "cedar",
                "gate_count": 2,
                "terrain": "flat",
            },
        )

    assert response.status_code == 200, response.text
    assert response.json()["grand_total"] == _ESTIMATE["grand_total"]
    assert _auth_calls["n"] == 1
    assert _auth_calls["scopes"] == ["https://www.googleapis.com/auth/cloud-platform"]

    assert len(_sent) == 1
    request = _sent[0]
    url = str(request.url)
    project = main.GOOGLE_CLOUD_PROJECT
    assert url == (
        f"https://{passed_location}-aiplatform.googleapis.com/v1/projects/{project}"
        f"/locations/{passed_location}/publishers/google/models/gemini-2.5-flash:generateContent"
    )
    assert fallback_location not in url
    assert request.headers["authorization"] == f"Bearer {_TOKEN}"

    body = request.content.decode()
    assert "100" in body
    assert "cedar" in body

    # Gemini generateContent uses google-auth plus httpx, not the Vertex SDK.
    assert "vertexai" not in sys.modules
    assert "google.cloud" not in sys.modules
    assert "google.cloud.aiplatform" not in sys.modules
