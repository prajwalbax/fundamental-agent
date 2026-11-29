"""Turns a free-text request ("I want a fundamental analysis report on Tesla") into a ticker.

Two steps, and only the second is trusted:

1. The resolver model (RESOLVER_MODEL, default Groq `allam-2-7b`) reads the request and names
   the company and its best-guess ticker. Small models guess tickers wrong ("Reliance
   Industries" came back as "REJEL"), so this answer is a search hint, nothing more.
2. Yahoo Finance's search looks up the company name (and the guessed ticker). Only an equity
   it returns can be chosen; the model's ticker wins only when Yahoo lists it.

When the model can't be used (no key, Groq down, quota), the request's own words are
searched instead and the result says so (`method: "search"`, `note`). That is shown in the
UI, never hidden. A request that is already a ticker ("TSLA", "$KO") skips the model.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

import requests

from agent.config import settings

# Tickers become file paths (snapshots/<TICKER>/...), so anything run must match this.
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")
_DIRECT_RE = re.compile(r"^\$?([A-Za-z][A-Za-z0-9]{0,5}(?:[.\-][A-Za-z]{1,3})?)$")
_JSON_RE = re.compile(r"\{.*?\}", re.S)
MAX_QUERY_CHARS = 300

PROMPT = """Identify the publicly listed company that this request asks about.
Reply with one line of JSON and nothing else, in this form:
{"company": "<official company name>", "ticker": "<its main stock ticker>"}
If the request names no company, reply {"company": "", "ticker": ""}.

Request: """

# Words a request is wrapped in. Stripped only when the model is unavailable and the raw
# text has to be searched.
_FILLER = set("""
i want would like need a an the to on of for about please give me show get generate create
make run do can could you full fundamental fundamentals analysis analyse analyze report
reports research deep dive stock stocks share shares company equity valuation value on
is it worth buying buy overvalued undervalued tell what whats how and with in
""".split())


class ResolveError(Exception):
    """The request names no company Yahoo Finance can find."""


@dataclass
class Match:
    ticker: str
    name: str
    exchange: str = ""


@dataclass
class Resolution:
    query: str
    ticker: str
    name: str
    exchange: str
    method: str  # "model" | "search" | "direct"
    model: Optional[str] = None
    model_company: str = ""
    model_ticker: str = ""
    note: str = ""
    alternatives: list[Match] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def is_valid_ticker(ticker: str) -> bool:
    return bool(TICKER_RE.match(ticker or ""))


# ---------------------------------------------------------------- the resolver model

def ask_model(query: str, model: Optional[str] = None) -> tuple[str, str]:
    """(company, ticker) as the resolver model names them. Raises on any transport problem."""
    tag = model or settings.resolver_model
    if not tag.startswith("groq:"):
        raise RuntimeError(f"resolver model must be a groq: tag, got '{tag}'")
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not set")
    resp = requests.post(
        f"{settings.groq_base_url}/chat/completions",
        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
        json={"model": tag[len("groq:"):], "messages": [{"role": "user", "content": PROMPT + query}],
              "temperature": 0, "seed": settings.ollama_seed, "max_tokens": 80},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Groq returned HTTP {resp.status_code}")
    text = resp.json()["choices"][0]["message"].get("content") or ""
    return parse_model_reply(text)


def parse_model_reply(text: str) -> tuple[str, str]:
    """Pull company and ticker out of the model's reply, tolerating prose around the JSON."""
    m = _JSON_RE.search(text or "")
    if not m:
        raise RuntimeError("resolver model gave no JSON")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise RuntimeError("resolver model gave unreadable JSON") from e
    company = str(data.get("company") or "").strip()[:120]
    ticker = str(data.get("ticker") or "").strip().upper().lstrip("$")[:12]
    return company, ticker


# ---------------------------------------------------------------- Yahoo Finance search

def yahoo_search(text: str, limit: int = 8) -> list[Match]:
    """Equities Yahoo Finance returns for this text, best first. Empty on any failure."""
    if not text.strip():
        return []
    try:
        import yfinance as yf

        quotes = yf.Search(text, max_results=limit, news_count=0).quotes or []
    except Exception:
        return []
    out = []
    for q in quotes:
        symbol = str(q.get("symbol") or "").upper()
        if q.get("quoteType") != "EQUITY" or not is_valid_ticker(symbol):
            continue
        out.append(Match(ticker=symbol, name=q.get("longname") or q.get("shortname") or symbol,
                         exchange=q.get("exchDisp") or q.get("exchange") or ""))
    return out


def _search_terms(query: str) -> str:
    words = re.findall(r"[A-Za-z0-9&.'\-]+", query)
    kept = [w for w in words if w.lower().strip("'s") not in _FILLER and w.lower() not in _FILLER]
    return " ".join(kept)


_GENERIC = {"inc", "corp", "corporation", "company", "co", "the", "ltd", "limited", "plc", "holdings",
            "group", "sa", "ag", "nv", "se", "class", "common", "stock", "shares"}


def _name_words(name: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 1 and w not in _GENERIC}


def _related(a: str, b: str) -> bool:
    """Whether two company names share a distinctive word (Yahoo pads results with unrelated
    names, e.g. Micron for "Tesla, Inc.")."""
    return bool(_name_words(a) & _name_words(b))


def _dedupe(matches: list[Match]) -> list[Match]:
    seen, out = set(), []
    for m in matches:
        if m.ticker not in seen:
            seen.add(m.ticker)
            out.append(m)
    return out


# ---------------------------------------------------------------- entry point

def resolve(query: str, *, model: Optional[str] = None,
            ask: Callable[[str, Optional[str]], tuple[str, str]] = ask_model,
            search: Callable[[str], list[Match]] = yahoo_search) -> Resolution:
    """Resolve a request to one Yahoo-listed equity. Raises ResolveError when none is found."""
    query = " ".join((query or "").split())[:MAX_QUERY_CHARS]
    if not query:
        raise ResolveError("Type a company name or a request such as 'a report on Tesla'.")
    tag = model or settings.resolver_model

    direct = _DIRECT_RE.match(query)
    if direct and (query.startswith("$") or query.isupper()):
        guess = direct.group(1).upper()
        found = _dedupe(search(guess))
        hit = next((m for m in found if m.ticker == guess), None)
        if hit:
            return Resolution(query=query, ticker=hit.ticker, name=hit.name, exchange=hit.exchange,
                              method="direct", alternatives=[m for m in found if m is not hit][:4])

    company = guess = ""
    note = ""
    try:
        company, guess = ask(query, tag)
        method = "model"
    except Exception as e:
        method = "search"
        note = f"The resolver model was unavailable ({e}), so your words were searched directly."

    if method == "model" and not company and not guess:
        raise ResolveError("That request doesn't seem to name a company. Try 'a report on Tesla'.")

    found: list[Match] = []
    if method == "model":
        if company:
            found += search(company)
        if guess and is_valid_ticker(guess):
            # only the exact ticker: Yahoo's other hits for a symbol are loose neighbours
            found += [m for m in search(guess) if m.ticker == guess]
    else:
        found += search(_search_terms(query) or query)
    found = _dedupe(found)
    if not found:
        name = company or _search_terms(query) or query
        raise ResolveError(f"No listed company matching '{name}' was found on Yahoo Finance.")

    # The model's ticker wins only when Yahoo lists it; otherwise the best search hit does.
    chosen = next((m for m in found if guess and m.ticker == guess), found[0])
    if method == "model" and guess and chosen.ticker != guess:
        note = (f"The model suggested '{guess}', which Yahoo Finance doesn't list for this company, "
                f"so the closest listed match was used.")
    return Resolution(query=query, ticker=chosen.ticker, name=chosen.name, exchange=chosen.exchange,
                      method=method, model=tag if method == "model" else None,
                      model_company=company, model_ticker=guess, note=note,
                      alternatives=[m for m in found if m is not chosen
                                    and _related(m.name, company or chosen.name)][:4])
