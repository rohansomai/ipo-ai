"""Optional AI reading (phase 3b). Off unless IPO_AI_PROVIDER=ollama.

What the model may do: answer ONE narrow question about 1-2 pages, in JSON, with the exact sentence it relied on.
What it may not do: decide a colour, do arithmetic, or have an answer shown without its quote being found, word for
word, on the page it names. An answer that fails that check is thrown away: the item then stays "Read this page".
Code, not the model, turns a customer-share answer into a colour."""
import json
import os
import re
import time
import urllib.request

from analysis import textchecks as T

HOST = os.environ.get("IPO_OLLAMA_HOST", "http://localhost:11434")
MODEL = os.environ.get("IPO_AI_MODEL", "llama3.2:3b")
CTX = 6144
TIMEOUT_S = 300


def provider():
    return os.environ.get("IPO_AI_PROVIDER", "none").lower()


QUESTIONS = {
    "key_management": "Does the company say it depends on its promoters or a few key managers? If yes, name who.",
    "industry_growth": "What growth rate (CAGR) of its industry or market does the company quote, and for which years?",
    "market_position": "What market share or rank in its market does the company claim, and in what?",
    "competition": "Which competitors does the company name?",
    "government_policy": "Which government policy, subsidy, incentive or regulation does the business rely on?",
    "moat": "What protects the company from competitors, such as licences, patents, approvals or long contracts?",
    "volume_vs_price": "Does the company say its revenue grew because it sold more units (volume) or charged more (price)? Quote what it says.",
    "customer_concentration": "What share of revenue came from its largest customer, top 5 customers or top 10 customers in the latest year? Give the percentages.",
}

PROMPT = """You read one or two pages of an Indian IPO prospectus and answer one question about them.

Question: {question}

Rules:
- Use only the pages below. Do not use outside knowledge.
- If the pages do not answer the question, set "answer" to null.
- "answer": at most two plain sentences a first-time investor can follow.
- "page": the page number (as written in the PAGE line) the answer comes from.
- "quote": ONE sentence copied exactly, word for word, from that page, that supports the answer.
Reply with JSON only: {{"answer": ..., "page": ..., "quote": ...}}

{pages}
"""


def _chat(prompt):
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0, "num_ctx": CTX}}).encode()
    req = urllib.request.Request(f"{HOST}/api/generate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.loads(json.loads(r.read())["response"])


def _norm(s):
    s = re.sub(r"[“”\"'‘’`]", "", s or "")
    return re.sub(r"[\s­]+", "", s).lower()          # words may be split across lines; compare without spaces


def verified(quote, page_text):
    """The quote is a real, substantial piece of the page."""
    q = _norm(quote)
    return len(q) >= 40 and q in _norm(page_text)


def ask(item_id, pages, candidates):
    """candidates: page numbers (1-based) to show the model. Returns a dict or None (nothing usable / not verified)."""
    shown = [p for p in candidates][:2]
    text = "\n\n".join(f"=== PAGE {p} ===\n{T._flat(pages[p - 1])[:5500]}" for p in shown)
    started = time.time()
    try:
        out = _chat(PROMPT.format(question=QUESTIONS[item_id], pages=text))
    except Exception as e:                                   # server down, timeout, bad JSON: item stays unread
        return {"error": str(e)[:120]}
    res = {"seconds": round(time.time() - started, 1), "model": MODEL, "raw_answer": out.get("answer")}
    answer, page, quote = out.get("answer"), out.get("page"), out.get("quote")
    try:
        page = int(re.sub(r"\D", "", str(page)))
    except ValueError:
        page = None
    if not answer or not isinstance(answer, str):
        return {**res, "verified": False, "why": "the model found no answer on these pages"}
    if page not in shown:
        return {**res, "verified": False, "why": "the page named was not one shown"}
    if not verified(quote, pages[page - 1]):
        return {**res, "verified": False, "why": "the quote was not found on the page"}
    return {**res, "verified": True, "answer": answer.strip(), "page": page, "quote": T._quote(quote)}


# ---- customer shares: the model finds the sentence, code reads the number and sets the colour -------------------------

def customer_from_ai(res):
    """Turn a verified customer answer into the same shape check_customers returns, or None."""
    if not res or not res.get("verified"):
        return None
    shares = T.customer_shares(res["quote"])
    if not shares:
        return None
    item = {"id": "customer_concentration", "colour": None, "value_text": None, "evidence": [],
            "reason": "A small AI model located this sentence; code read its numbers and applied the rules."}
    return T.colour_customers(item, {n: (pct, res["page"], res["quote"]) for n, pct in shares})


def run(pages, wanted, evidence_pages):
    """wanted: item ids. evidence_pages: {item_id: [page numbers]}. Returns {item_id: result}."""
    out = {}
    for item in wanted:
        cands = evidence_pages.get(item) or []
        if cands:
            out[item] = ask(item, pages, cands)
    return out
