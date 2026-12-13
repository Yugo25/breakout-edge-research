"""Price data is not redistributed with this repository (see data/README.md).

Tests that need the downloaded price files are reported as *skipped* instead of
failing when those files are absent, so that `python3 -m pytest` works on a
fresh clone. After fetching the data (data/fetch_data.sh), every test runs.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

collect_ignore = []
if not (ROOT / "data/ohlcv-1h-oanda/XAUUSD.json").exists():
    # loads price data at import time
    collect_ignore.append("test_partner_measure.py")


def _is_missing_data(excinfo) -> bool:
    if excinfo is None:
        return False
    err = excinfo.value
    return isinstance(err, FileNotFoundError) and "ohlcv" in str(err)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.failed and _is_missing_data(call.excinfo):
        rep.outcome = "skipped"
        rep.longrepr = (str(item.path), item.location[1] or 0,
                        "Skipped: price data not downloaded (see data/README.md)")
