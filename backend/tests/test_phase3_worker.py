"""The worker trusts the page checker only when it finished, and gives calc.py only the figures it confirmed."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from analysis import worker

RAW = json.loads((Path(__file__).parent / "fixtures" / "integris_statement_pages.json").read_text(encoding="utf-8"))
PAGES = [""] * 422
for n, t in RAW.items():
    PAGES[int(n) - 1] = t


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(worker, "_load", lambda name: SimpleNamespace(load_pages=lambda pdf, cache_dir: PAGES))
    calls = []

    def install(verify):
        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[-1].endswith("figures.json"):
                facts_seen = json.loads((Path(cmd[-1]).parent / "facts.json").read_text(encoding="utf-8"))
                calls.append(("calc saw", len(facts_seen)))
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return verify(json.loads((Path(cmd[-1]) / "facts.json").read_text(encoding="utf-8")))
        monkeypatch.setattr(worker.subprocess, "run", run)
        return calls
    return install


def test_a_crashed_checker_fails_the_run(fake, tmp_path):
    fake(lambda facts: SimpleNamespace(returncode=1, stdout="", stderr="Traceback ... JSONDecodeError"))
    with pytest.raises(RuntimeError, match="did not finish"):
        worker.run("x.pdf", str(tmp_path), "Co")


def test_failed_figures_are_kept_as_evidence_but_not_given_to_calc(fake, tmp_path):
    calls = fake(lambda facts: SimpleNamespace(
        returncode=1, stderr="", stdout=f"FAIL #1 {facts[0]['metric']} wrong column\n\n{len(facts)} facts checked: 1 FAIL, 0 WARN"))
    out = worker.run("x.pdf", str(tmp_path), "Co")
    assert out["facts"][0]["verified"] == 0 and all(f["verified"] for f in out["facts"][1:])
    assert ("calc saw", len(out["facts"]) - 1) in calls
