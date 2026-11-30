import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest


@pytest.fixture(autouse=True)
def _fresh_groq_pacer():
    """The Groq pacers and the daily-quota memory are process-wide; give every test a clean
    slate so one test's simulated rate limit or quota can't affect another."""
    from agent.llm import client

    client._PACERS.clear()
    client._EXHAUSTED.clear()
    yield
    client._PACERS.clear()
    client._EXHAUSTED.clear()
