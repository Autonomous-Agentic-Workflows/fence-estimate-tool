"""Smoke tests for /info and /estimate — no cloud credentials or litellm required."""

from __future__ import annotations

import json
import sys
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

SAMPLE_ESTIMATE = {
    "line_items": [
        {"item": "4x4 cedar posts (8 ft)", "quantity": 14, "unit_cost": 12.5, "total_cost": 175.0},
        {"item": "2x4 cedar rails", "quantity": 28, "unit_cost": 6.0, "total_cost": 168.0},
        {"item": "1x6 cedar pickets", "quantity": 200, "unit_cost": 3.5, "total_cost": 700.0},
        {"item": "Concrete bags", "quantity": 28, "unit_cost": 5.0, "total_cost": 140.0},
        {"item": "Gates with hardware", "quantity": 2, "unit_cost": 150.0, "total_cost": 300.0},
    ],
    "labor_hours": 24.5,
    "total_material_cost": 1483.0,
    "total_labor_cost": 980.0,
    "grand_total": 2463.0,
    "notes": "Assumptions: posts every 8 ft; mocked response for smoke tests.",
    "estimated_installation_days": 3,
}


def test_root_serves_landing_with_relative_asset_paths():
    response = client.get("/")
    assert response.status_code == 200
    body = response.text
    assert 'href="../static/index.css"' in body
    assert 'src="../static/index.js"' in body
    assert 'id="postsValue">17</strong>' in body


def test_fastapi_docs_and_health_endpoints():
    assert client.get("/docs").status_code == 200
    assert client.get("/health").status_code == 200


def test_root_returns_html():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_info_returns_ok_status():
    response = client.get("/info")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Fence Estimate Tool"
    assert body["status"] == "ok"
    assert "/estimate" in body["endpoints"]
    assert "/info" in body["endpoints"]


def test_estimate_returns_itemized_response_with_mocked_gemini():
    mock_response = MagicMock()
    mock_response.choices = [MagicMock()]
    mock_response.choices[0].message.content = json.dumps(SAMPLE_ESTIMATE)

    mock_litellm = MagicMock()
    mock_litellm.completion.return_value = mock_response

    # estimate() does `import litellm` at call time — inject a stub so CI needs no Vertex/Gemini.
    with patch.dict(sys.modules, {"litellm": mock_litellm}):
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

    assert response.status_code == 200
    body = response.json()
    assert body["grand_total"] == SAMPLE_ESTIMATE["grand_total"]
    assert body["labor_hours"] == SAMPLE_ESTIMATE["labor_hours"]
    assert len(body["line_items"]) == len(SAMPLE_ESTIMATE["line_items"])
    assert body["notes"] == SAMPLE_ESTIMATE["notes"]
    mock_litellm.completion.assert_called_once()
    call_kwargs = mock_litellm.completion.call_args.kwargs
    assert call_kwargs["model"] == "vertex_ai/gemini-2.5-flash"
    assert "vertex_project" in call_kwargs
    assert "vertex_location" in call_kwargs
