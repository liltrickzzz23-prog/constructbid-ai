"""Test servers started as separate processes get the same clock as the test run (see tests/conftest.py)."""
import os
_t = os.environ.get("CB_TEST_EPOCH")
if _t:
    try:
        import time as _time, time_machine as _tm
        _tm.travel(float(_t) + (_time.time() - float(os.environ["CB_TEST_REAL"])), tick=True).start()
    except Exception as e: print("test clock not applied:", type(e).__name__, flush=True)
