"""Phase 3 pipeline tests: safe zip extraction, idempotent storage, failure handling, checklist scoring, API."""
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from analysis import checklist, pipeline, statements as S
from collectors.http import FetchError
from app import db, services
from tests.test_phase1 import TODAY, conn, seed          # noqa: F401  (fixtures reused)
from tests.test_phase3_parse import RAW

PDF = b"%PDF-1.4\n" + b"x" * 200


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


# ---------- download and unzip ----------
def test_extract_takes_largest_pdf_and_ignores_member_paths(tmp_path):
    z = make_zip({"../../evil.pdf": b"%PDF-1.4\n" + b"y" * 50, "GID.pdf": b"%PDF-1.4\n" + b"z" * 100, "RHP.pdf": PDF})
    dest = tmp_path / "rhp.pdf"
    sha, size = pipeline.extract_rhp_pdf(z, dest)
    assert dest.read_bytes() == PDF and size == len(PDF)
    assert not (tmp_path.parent / "evil.pdf").exists()


def test_extract_rejects_non_pdf_and_empty_zip(tmp_path):
    with pytest.raises(ValueError):
        pipeline.extract_rhp_pdf(make_zip({"a.pdf": b"not a pdf at all"}), tmp_path / "x.pdf")
    assert not (tmp_path / "x.part").exists()
    with pytest.raises(ValueError):
        pipeline.extract_rhp_pdf(make_zip({"readme.txt": b"hi"}), tmp_path / "y.pdf")


class FakeClient:
    def __init__(self, body):
        self.body, self.calls = body, 0

    def get(self, url, referer=None, accept=None):
        self.calls += 1
        return self.body


def result_from_fixture():
    """A worker result built from the real Integris pages, with a small hand-made calc output."""
    pages = [""] * 422
    for n, t in RAW.items():
        pages[int(n) - 1] = t
    loc, _ = S.locate(pages)
    facts = []
    for k in ("pl", "bs", "cf"):
        f, _, _ = S.read_statement(k, pages, loc[k], "₹ million")
        facts += f
    for f in facts:
        f["verified"], f["verify_msg"] = 1, "quote found on the cited page"
    ratios = {"Revenue growth (12-month periods only)": {"FY24": "n/a", "FY25": "22.5%", "FY26": "35.5%"},
              "CFO / PAT": {"FY24": "n/a", "FY25": "2.20x", "FY26": "0.80x"}}
    return {"basis": {"pl": "consolidated"}, "unit": "₹ million", "periods": ["FY24", "FY25", "FY26"], "pages": loc,
            "warnings": [], "facts": facts, "page_count": 685,
            "results": {"ratios": ratios, "flags": {"CFO / PAT": "Amber"}}}


def fake_runner(result):
    def run(cmd, cwd=None, **kw):
        work = Path(cmd[-2])
        work.mkdir(parents=True, exist_ok=True)
        (work / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


@pytest.fixture
def issue(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    seed(conn)
    return "INTEGRIS"


def test_ensure_document_downloads_once(conn, issue):
    c = FakeClient(make_zip({"RHP.pdf": PDF}))
    d1 = pipeline.ensure_document(conn, c, issue)
    d2 = pipeline.ensure_document(conn, c, issue)
    assert c.calls == 1 and d1["id"] == d2["id"] and Path(d1["path"]).read_bytes() == PDF


# ---------- analysis run ----------
def test_analyze_stores_everything_and_is_idempotent(conn, issue):
    c = FakeClient(make_zip({"RHP.pdf": PDF}))
    runner = fake_runner(result_from_fixture())
    assert pipeline.needs_analysis(conn, issue)
    run_id = pipeline.analyze(conn, c, issue, runner)
    run = conn.execute("SELECT * FROM analysis_run WHERE id=?", (run_id,)).fetchone()
    assert run["status"] == "done" and run["unit"] == "₹ million"
    n_facts = conn.execute("SELECT COUNT(*) FROM fact WHERE run_id=?", (run_id,)).fetchone()[0]
    assert n_facts > 100
    assert not pipeline.needs_analysis(conn, issue)                    # finished at this code version: nothing to do
    res = pipeline.run_worker(pipeline.issue_dir(issue) / "x.pdf", pipeline.issue_dir(issue) / "w", "Co", fake_runner(result_from_fixture()))
    pipeline.ingest(conn, run_id, res)                                   # storing the same run twice must not duplicate
    assert conn.execute("SELECT COUNT(*) FROM fact WHERE run_id=?", (run_id,)).fetchone()[0] == n_facts


def test_failed_run_is_recorded_and_retried_at_most_three_times(conn, issue):
    c = FakeClient(make_zip({"RHP.pdf": PDF}))

    def boom(cmd, **kw):
        return SimpleNamespace(returncode=1, stdout="", stderr="pdf unreadable")
    for _ in range(3):
        assert pipeline.needs_analysis(conn, issue)
        with pytest.raises(RuntimeError):
            pipeline.analyze(conn, c, issue, boom)
    assert not pipeline.needs_analysis(conn, issue)
    assert [r["status"] for r in conn.execute("SELECT status FROM analysis_run")] == ["failed"] * 3
    # a new code version gets a fresh set of attempts
    pipeline.CODE_VERSION, old = "next", pipeline.CODE_VERSION
    try:
        assert pipeline.needs_analysis(conn, issue)
    finally:
        pipeline.CODE_VERSION = old


def test_restart_marks_running_runs_failed(conn, issue):
    doc = pipeline.ensure_document(conn, FakeClient(make_zip({"R.pdf": PDF})), issue)
    conn.execute("INSERT INTO analysis_run(symbol, document_id, code_version, status, started_at) VALUES (?,?,?,?,?)",
                 (issue, doc["id"], pipeline.CODE_VERSION, "running", "2026-12-08T00:00:00+00:00"))
    conn.commit()
    pipeline.mark_stale_runs(conn)
    assert conn.execute("SELECT status FROM analysis_run").fetchone()[0] == "failed"


# ---------- checklist ----------
def test_checklist_scores_and_excludes_unjudged():
    res = result_from_fixture()
    facts = [f for f in res["facts"]]
    ev = checklist.evaluate({"ratios": res["results"]["ratios"], "flags": res["results"]["flags"]}, facts)
    by = {i["id"]: i for i in ev["items"]}
    assert by["revenue_growth"]["colour"] == "Green" and by["revenue_growth"]["value"] == pytest.approx(0.355)
    assert by["cfo_pat"]["colour"] == "Amber"
    assert by["profitability"]["colour"] == "Amber"                   # FY24 loss, later profits
    assert by["roe"]["colour"] is None and by["roe"]["reason"]        # not in the ratios: excluded, with a reason
    s = ev["score"]
    assert s["judged"] == len([i for i in ev["items"] if i["colour"]]) and s["of_tracker"] == 45


def test_loss_in_latest_year_fails_the_gate():
    facts = [{"metric": "pat", "period": p, "value": v, "verified": 1} for p, v in (("FY24", 5.0), ("FY25", 3.0), ("FY26", -2.0))]
    ev = checklist.evaluate({"ratios": {}, "flags": {}}, facts)
    assert ev["score"]["failed_gates"] == ["profitability"]


def test_unverified_facts_are_not_used_for_the_profit_check():
    facts = [{"metric": "pat", "period": p, "value": 1.0, "verified": 0} for p in ("FY24", "FY25", "FY26")]
    ev = checklist.evaluate({"ratios": {}, "flags": {}}, facts)
    assert next(i for i in ev["items"] if i["id"] == "profitability")["colour"] is None


def test_every_catalog_item_is_complete():
    for c in checklist.catalog():
        assert c["title"] and c["what"] and c["why"], c["id"]
        assert c["rule"]["kind"] in ("higher_better", "lower_better", "calc_flag", "special", "text", "read", "info")
        assert c["green"] or c["rule"]["kind"] in ("read", "info"), c["id"]           # 'read' items are not coloured


def test_parse_value():
    assert checklist.parse_value("22.5%") == pytest.approx(0.225)
    assert checklist.parse_value("1.20x") == 1.2 and checklist.parse_value("105 days") == 105
    assert checklist.parse_value("n/a") is None


# ---------- API ----------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api3.db")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    c = db.connect()
    seed(c)
    pipeline.analyze(c, FakeClient(make_zip({"RHP.pdf": PDF})), "INTEGRIS", fake_runner(result_from_fixture()))
    c.close()
    monkeypatch.setattr(services, "today_ist", lambda now=None: TODAY)
    from app.main import app
    return TestClient(app)


def test_api_analysis_and_evidence(client):
    a = client.get("/api/ipos/integris/analysis").json()
    assert a["available"] and a["unit"] == "₹ million" and a["unverified_facts"] == 0
    assert a["checklist"]["score"]["of_tracker"] == 45 and "Read this page" in a["scope_note"]
    e = client.get("/api/ipos/integris/evidence").json()
    rev = next(f for f in e["facts"] if f["metric"] == "revenue" and f["period"] == "FY26")
    assert rev["value"] == 25786.0 and rev["page"] == 419 and rev["verified"] == 1 and "Revenue from operations" in rev["quote"]


def test_api_analysis_not_available_cases(client):
    assert client.get("/api/ipos/nope/analysis").status_code == 404
    other = next(i["symbol"] for i in client.get("/api/ipos?tab=all").json()["ipos"] if i["symbol"] != "INTEGRIS")
    r = client.get(f"/api/ipos/{other}/analysis").json()
    assert r["available"] is False and r["reason"]
    assert client.get(f"/api/ipos/{other}/evidence").json()["available"] is False


def test_old_database_gains_analysis_tables(tmp_path):
    c = db.connect(tmp_path / "old.db")
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"document", "analysis_run", "fact", "metric_result"} <= names


def test_a_run_that_reads_nothing_is_empty_and_explained(client, monkeypatch, tmp_path):
    c = db.connect()
    empty = dict(result_from_fixture(), facts=[], results=None, warnings=["bs: statement not found"])
    run_id = c.execute("SELECT id FROM analysis_run WHERE symbol='INTEGRIS'").fetchone()[0]
    pipeline.ingest(c, run_id, empty)
    assert c.execute("SELECT status FROM analysis_run WHERE id=?", (run_id,)).fetchone()[0] == "empty"
    assert not pipeline.needs_analysis(c, "INTEGRIS")                   # not retried until the code changes
    c.close()
    r = client.get("/api/ipos/integris/analysis").json()
    assert r["status"] == "empty" and "could not read" in r["note"]
    assert {i["kind"] for i in r["checklist"]["items"]} <= {"text", "read", "info"}      # only the text checks are shown


def test_a_lender_gets_no_general_checklist(client):
    c = db.connect()
    c.execute("UPDATE analysis_run SET sector='bank_nbfc' WHERE symbol='INTEGRIS'")
    c.commit()
    c.close()
    r = client.get("/api/ipos/integris/analysis").json()
    assert r["status"] == "lender" and "lender" in r["note"]
    ids = {i["id"] for i in r["checklist"]["items"]}
    assert "litigation" in ids and "debt_equity" not in ids                    # text checks apply, ratios do not


def test_old_analysis_run_table_gains_sector_column(tmp_path):
    import sqlite3
    p = tmp_path / "older.db"
    raw = sqlite3.connect(p)
    raw.execute("CREATE TABLE analysis_run (id INTEGER PRIMARY KEY, symbol TEXT, document_id INTEGER, code_version TEXT, "
                "status TEXT, started_at TEXT)")
    raw.close()
    c = db.connect(p)
    assert "sector" in {r[1] for r in c.execute("PRAGMA table_info(analysis_run)")}


def test_failed_downloads_are_counted_and_pause_the_issue(conn, issue):
    class Down:
        def get(self, *a, **k):
            raise FetchError("HTTP 404")
    for _ in range(pipeline.MAX_ATTEMPTS):
        assert pipeline.needs_analysis(conn, issue)
        with pytest.raises(FetchError):
            pipeline.analyze(conn, Down(), issue)
    assert not pipeline.needs_analysis(conn, issue)                    # paused: the queue moves on to other issues
    conn.execute("UPDATE download_failure SET last_at='2020-01-01T00:00:00+00:00'")
    assert pipeline.needs_analysis(conn, issue)                        # tried again after the pause


def test_same_file_at_a_new_address_is_not_analysed_again(conn, issue):
    c = FakeClient(make_zip({"RHP.pdf": PDF}))
    first = pipeline.analyze(conn, c, issue, fake_runner(result_from_fixture()))
    conn.execute("UPDATE ipo SET rhp_url='https://example.test/moved.zip' WHERE symbol=?", (issue,))
    assert pipeline.analyze(conn, c, issue, fake_runner(result_from_fixture())) == first
    assert not pipeline.needs_analysis(conn, issue)
    assert conn.execute("SELECT COUNT(*) FROM document").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM analysis_run").fetchone()[0] == 1


def test_evidence_follows_the_run_the_checklist_uses(client):
    c = db.connect()
    run_id = c.execute("SELECT id FROM analysis_run WHERE symbol='INTEGRIS'").fetchone()[0]
    c.execute("INSERT INTO analysis_run(symbol, document_id, code_version, status, started_at, finished_at, message) "
              "SELECT symbol, document_id, 'newer', 'empty', started_at, finished_at, '0 facts' FROM analysis_run WHERE id=?", (run_id,))
    c.commit()
    c.close()
    assert client.get("/api/ipos/integris/analysis").json()["status"] == "empty"
    assert client.get("/api/ipos/integris/evidence").json()["available"] is False


def test_health_reports_why_a_job_failed(client):
    c = db.connect()
    c.execute("INSERT INTO collector_run(name, started_at, finished_at, ok, rows, message) VALUES "
              "('analysis', '2026-12-09T00:00:00+00:00', '2026-12-09T00:01:00+00:00', 0, 0, 'INTEGRIS: HTTP 404')")
    c.commit()
    c.close()
    a = client.get("/api/health").json()["collectors"]["analysis"]
    assert a["last_run_ok"] is False and a["last_message"] == "INTEGRIS: HTTP 404"


def test_a_lender_whose_statements_were_not_read_is_still_explained_as_a_lender(client):
    c = db.connect()
    c.execute("UPDATE analysis_run SET sector='bank_nbfc', status='empty' WHERE symbol='INTEGRIS'")
    c.commit()
    c.close()
    assert client.get("/api/ipos/integris/analysis").json()["status"] == "lender"
    assert client.get("/api/ipos/integris/evidence").json()["available"] is False
