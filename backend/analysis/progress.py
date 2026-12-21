"""Which analysis step is running right now, for the status shown to waiting users.

In memory only: the scheduler job and the API run in the same server process. After a restart the information is simply
absent and the database row (analysis_run.status = 'running') is used instead.
"""
import threading
import time

STAGES = {"anchors": "Reading the anchor investors' letter", "downloading": "Downloading the prospectus",
          "reading": "Reading the prospectus (statements, risks, offer terms)", "saving": "Saving the results"}
_lock = threading.Lock()
_now = {}


def set_stage(symbol, stage):
    with _lock:
        prev = _now.get("since") if _now.get("symbol") == symbol else None
        _now.clear()
        _now.update(symbol=symbol, stage=stage, since=prev or time.time(), stage_since=time.time())


def clear():
    with _lock:
        _now.clear()


def current():
    with _lock:
        return dict(_now) if _now else None
