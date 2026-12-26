"""Render every page through the real app router and fail on any exception.

Uses live data (or the cache/snapshot), so it's marked slow: `pytest -m "not slow"` skips it.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted((ROOT / "views").glob("*.py"))


@pytest.mark.slow
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_renders(page):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300).run()
    at.switch_page(f"views/{page.name}").run()
    assert not at.exception, [e.message for e in at.exception]
