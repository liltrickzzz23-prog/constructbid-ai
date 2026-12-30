"""One clock for the whole run. The suite takes several minutes and builds dates ("due in 6 days") when files are
imported; a run that crossed midnight Eastern used to fail because the app's "today" moved under the tests. Every
process in the run (tests, app, servers started by browser tests, browser pages) starts at noon Eastern and ticks
normally, so the date can't change mid-run. CB_TEST_START="2026-03-08T12:00" picks another start, such as a daylight
saving or year-end date."""
import os, sys, time, subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
import time_machine

os.environ.setdefault("SIGNUPS_PER_HOUR", "1000000")
ET = ZoneInfo("America/New_York"); _real = time.time()
_start = os.environ.get("CB_TEST_START")
_t0 = datetime.fromisoformat(_start).replace(tzinfo=ET) if _start else datetime.now(ET).replace(hour=12, minute=0, second=0, microsecond=0)
os.environ["CB_TEST_EPOCH"] = str(_t0.timestamp()); os.environ["CB_TEST_REAL"] = str(_real)
_trav = time_machine.travel(_t0, tick=True); _trav.start()

_popen = subprocess.Popen.__init__
def _with_clock(self, *a, **k):
    if k.get("env") is not None and any("uvicorn" in str(x) for x in (a[0] if a else k.get("args") or [])):
        e = dict(k["env"]); here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clock")
        e["PYTHONPATH"] = here + os.pathsep + e.get("PYTHONPATH", ""); e["CB_TEST_EPOCH"] = os.environ["CB_TEST_EPOCH"]; e["CB_TEST_REAL"] = os.environ["CB_TEST_REAL"]; k["env"] = e
    return _popen(self, *a, **k)
subprocess.Popen.__init__ = _with_clock

try:                                                   # pages opened by browser tests read the same date
    from playwright.sync_api import Browser
    _ctx, _page = Browser.new_context, Browser.new_page
    _js = "(()=>{const off=%d-Date.now();const D=Date;class T extends D{constructor(...a){a.length?super(...a):super(D.now()+off)}static now(){return D.now()+off}}window.Date=T})()"
    def _install(o): o.add_init_script(_js % int(time.time() * 1000)); return o
    Browser.new_context = lambda self, **k: _install(_ctx(self, **k)); Browser.new_page = lambda self, **k: _install(_page(self, **k))
except ImportError: pass


import pytest
MATCHES_ON_PURPOSE = {"test_integrity", "test_sync"}      # these check matching itself, with the download replaced by a stand-in

@pytest.fixture(autouse=True)
def _no_real_lookups(request, monkeypatch):
    """Saving a company profile starts a SAM.gov lookup in the background. Run alone, some tests used to wait on the real
    site; whether they did depended on which test ran before them."""
    if request.module.__name__.split(".")[-1] in MATCHES_ON_PURPOSE: monkeypatch.delenv("SKIP_BACKGROUND_MATCH", raising=False)
    else: monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")
