"""Golden-set regression gate: every frozen snapshot under tests/golden/ must rebuild to
exactly its approved analysis record. Offline. Accept an intended change with
`python -m agent golden approve <TICKER>`."""
import pytest

from agent import golden

TICKERS = golden.tickers()


@pytest.mark.skipif(not TICKERS, reason="no golden tickers captured yet (python -m agent golden capture ...)")
@pytest.mark.parametrize("ticker", TICKERS or ["none"])
def test_golden_record_is_unchanged(ticker):
    changes = golden.diff(ticker)
    assert not changes, f"{ticker}: {len(changes)} figure change(s):\n" + "\n".join(changes[:30])
