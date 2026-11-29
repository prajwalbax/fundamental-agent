import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest


@pytest.fixture(autouse=True)
def _fresh_groq_pacer():
    """The Groq token-budget pacer is process-wide; give every test a clean one so one
    test's simulated rate limit can't make another wait."""
    from agent.llm import client

    client._PACER = client._GroqPacer()
    yield
