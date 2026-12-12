"""Landing page static defaults must match the client-side estimate formulas."""

from __future__ import annotations

import math
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LANDING_HTML = REPO_ROOT / "templates" / "index.html"


def _slider_default(html: str, element_id: str) -> int:
    match = re.search(
        rf'<input[^>]*\bid="{element_id}"[^>]*\bvalue="(\d+)"',
        html,
    )
    if not match:
        match = re.search(
            rf'\bvalue="(\d+)"[^>]*\bid="{element_id}"',
            html,
        )
    assert match, f'missing default value for slider "{element_id}"'
    return int(match.group(1))


def _strong_text(html: str, element_id: str) -> int:
    match = re.search(
        rf'<strong[^>]*\bid="{element_id}"[^>]*>(\d+)</strong>',
        html,
    )
    assert match, f'missing static placeholder for "{element_id}"'
    return int(match.group(1))


def test_default_posts_match_js_formula():
    """Same formula as static/index.js update(): ceil(length/8) + 1 + gateCount."""
    html = LANDING_HTML.read_text(encoding="utf-8")
    length_ft = _slider_default(html, "length")
    height_ft = _slider_default(html, "height")
    gate_count = _slider_default(html, "gates")

    expected_posts = math.ceil(length_ft / 8) + 1 + gate_count
    expected_rails = math.ceil(length_ft / 8) * (3 if height_ft >= 6 else 2)

    assert _strong_text(html, "postsValue") == expected_posts
    assert _strong_text(html, "railsValue") == expected_rails


def test_pages_action_links_target_readme_sections():
    js = (REPO_ROOT / "static" / "index.js").read_text(encoding="utf-8")
    assert "autonomous-agentic-workflows.github.io" not in js  # hostname check is runtime
    assert "fence-estimate-tool#api" in js
    assert "fence-estimate-tool#get-health" in js
    assert '.endsWith(".github.io")' in js