"""Every dashboard section renders against the real precomputed results.

Skipped when the results have not been generated (e.g. a fresh clone).
"""

from __future__ import annotations

import pytest

from marketlens.config import PROJECT_ROOT
from marketlens.results import available

pytestmark = pytest.mark.snapshot

streamlit_testing = pytest.importorskip("streamlit.testing.v1")

APP = PROJECT_ROOT / "app" / "streamlit_app.py"
SECTIONS = [
    "overview",
    "performance",
    "crashes",
    "calendar",
    "economy",
    "forecasts",
    "strategies",
    "lump_sum",
]


@pytest.fixture(autouse=True)
def _needs_results() -> None:
    if not all(available(m) for m in ("m2", "m3", "m4", "m5", "m6", "m7")):
        pytest.skip("results not generated; run the scripts/run_m*_analysis.py scripts")


def test_there_are_eight_sections() -> None:
    assert sorted(p.stem for p in (APP.parent / "sections").glob("*.py")) == sorted(SECTIONS)


@pytest.mark.parametrize("section", SECTIONS)
def test_section_renders_without_errors(section: str) -> None:
    app = streamlit_testing.AppTest.from_file(str(APP), default_timeout=120)
    app.run()
    app.switch_page(f"sections/{section}.py").run()
    assert not app.exception, [e.message for e in app.exception]
    assert not app.warning, [w.body for w in app.warning]  # a warning means missing results
    # Every section ends with the same caveats and sources block.
    assert [h.value for h in app.subheader][-2:] == ["Caveats", "Sources"]
