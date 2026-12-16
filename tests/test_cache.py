import pandas as pd

from data.cache import OHLCVCache


def _frame():
    return pd.DataFrame(
        {"open": [10.0], "high": [11.0], "low": [9.0], "close": [10.0], "volume": [100.0]},
        index=pd.to_datetime(["2026-01-02"]),
    )


def test_corrupt_parquet_is_quarantined_and_can_be_replaced(tmp_path):
    cache = OHLCVCache(tmp_path)
    cache._parquet_path("BROKEN").write_bytes(b"not parquet")

    assert cache.read("BROKEN") is None
    assert list(tmp_path.glob("BROKEN.parquet.corrupt-*"))

    cache.write("BROKEN", _frame(), source="test")
    result = cache.read("BROKEN")
    assert result is not None
    assert len(result) == 1
