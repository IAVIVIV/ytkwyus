from datetime import datetime
from ytkw.stats_job import floor_to_bucket

def test_floor_to_bucket_12h():
    dt = datetime(2025, 12, 5, 13, 15, 0)  # UTC naive
    b = floor_to_bucket(dt, 12)
    assert b.hour in (0, 12)
    assert b.minute == 0 and b.second == 0
