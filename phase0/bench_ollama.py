"""Phase 0 benchmark: can a small local model answer narrow RHP questions, with a quote we can verify?

Usage: python -I -X utf8 bench_ollama.py <model> <rhp.pdf>
Each question gives the model ONE page, asks for JSON {answer, quote}, and the script checks
(a) the quote really appears on the page and (b) the answer matches the expected value.
"""
import json, re, sys, time
import httpx
from pypdf import PdfReader

model, pdf = sys.argv[1], sys.argv[2]
reader = PdfReader(pdf)
norm = lambda t: re.sub(r"\s+", " ", t).strip().lower()

QUESTIONS = [
    # (pdf page, question, expected answer substring (lowercase), label)
    (88, "What share of the Non-Institutional portion is reserved for applicants with an application size above Rs 0.20 million and up to Rs 1.00 million? Answer like 'one-third'.", "one", "NII small share"),
    (88, "What is the minimum allotment to each Non-Institutional Bidder, in the words of the document? Answer with the phrase.", "minimum application size", "NII minimum allotment"),
    (3, "Under which Regulation of the SEBI ICDR Regulations is this Offer being made? Answer like '6(1)' or '6(2)'.", "6(2)", "Eligibility regulation"),
    (3, "What is the maximum share of the Offer available for Retail Individual Bidders? Answer with a percentage.", "10%", "Retail share"),
]

SYSTEM = ("You read one page of an Indian IPO offer document. Answer ONLY from the page. "
          "Reply with JSON only: {\"answer\": \"...\", \"quote\": \"an exact sentence or phrase copied from the page that supports the answer\"}. "
          "If the page does not say, reply {\"answer\": null, \"quote\": null}.")

rows, total = [], 0.0
for page, q, expect, label in QUESTIONS:
    text = reader.pages[page - 1].extract_text() or ""
    t0 = time.time()
    r = httpx.post("http://localhost:11434/api/chat", timeout=1800, json={
        "model": model, "stream": False, "format": "json",
        "options": {"temperature": 0, "num_ctx": 4096},
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": f"PAGE TEXT:\n{text}\n\nQUESTION: {q}"}]}).json()
    def parse(resp):
        try:
            return json.loads(resp["message"]["content"])
        except Exception:
            return {"answer": None, "quote": None}
    out = parse(r)
    quote_ok = bool(out.get("quote")) and norm(out["quote"]) in norm(text)
    retried = False
    if not quote_ok:           # one retry: ask for a word-for-word copy
        retried = True
        r2 = httpx.post("http://localhost:11434/api/chat", timeout=1800, json={
            "model": model, "stream": False, "format": "json",
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"PAGE TEXT:\n{text}\n\nQUESTION: {q}"},
                         {"role": "assistant", "content": r["message"]["content"]},
                         {"role": "user", "content": "Your quote is not an exact copy of the page. Copy one sentence from the page word for word, with no changes, and answer again in the same JSON format."}]}).json()
        out2 = parse(r2)
        if out2.get("quote") and norm(out2["quote"]) in norm(text):
            out, r, quote_ok = out2, r2, True
    dt = time.time() - t0
    total += dt
    ans_ok = bool(out.get("answer")) and expect.rstrip("%") in norm(str(out["answer"]))
    ev = r.get("eval_count", 0)
    rows.append({"label": label, "seconds": round(dt, 1), "quote_on_page": quote_ok, "answer_correct": ans_ok, "retried": retried,
                 "answer": out.get("answer"), "out_tokens": ev,
                 "tok_per_s": round(ev / (r.get("eval_duration", 1) / 1e9), 1) if ev else None,
                 "prompt_tokens": r.get("prompt_eval_count")})

print(json.dumps({"model": model, "total_seconds": round(total, 1), "results": rows}, indent=2, ensure_ascii=False))
print(f"\n{model}: answers correct {sum(x['answer_correct'] for x in rows)}/{len(rows)}, "
      f"quotes verified {sum(x['quote_on_page'] for x in rows)}/{len(rows)}, {total:.0f}s total")
