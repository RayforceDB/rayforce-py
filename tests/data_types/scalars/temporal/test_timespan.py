import datetime as dt

import numpy as np

from rayforce import types as t
from rayforce.utils import python_to_ray, ray_to_python


def test_timespan_from_timedelta():
    span = t.Timespan(dt.timedelta(days=2, hours=3, microseconds=5))
    assert span.value == dt.timedelta(days=2, hours=3, microseconds=5)
    assert span.to_nanos() == ((2 * 86400 + 3 * 3600) * 1_000_000 + 5) * 1000


def test_timespan_from_nanos():
    span = t.Timespan(1_500_000_000)
    assert span.value == dt.timedelta(seconds=1, milliseconds=500)


def test_timespan_negative():
    span = t.Timespan(dt.timedelta(hours=-1))
    assert span.value == dt.timedelta(hours=-1)


def test_python_to_ray_timedelta_roundtrip():
    value = dt.timedelta(minutes=90)
    assert ray_to_python(python_to_ray(value)).value == value


def _timestamp_difference() -> t.Vector:
    # Reproduces issue #25: subtracting two Timestamp vectors yields a
    # Timespan vector that could not be read back.
    dates1 = t.Vector(
        [dt.datetime(2001, 1, 1), dt.datetime(2002, 2, 2), dt.datetime(2003, 3, 3)],
        ray_type=t.Timestamp,
    )
    dates2 = t.Vector(
        [dt.datetime(2004, 4, 4), dt.datetime(2005, 5, 5), dt.datetime(2006, 6, 6)],
        ray_type=t.Timestamp,
    )
    return dates2 - dates1


_EXPECTED = [
    dt.datetime(2004, 4, 4) - dt.datetime(2001, 1, 1),
    dt.datetime(2005, 5, 5) - dt.datetime(2002, 2, 2),
    dt.datetime(2006, 6, 6) - dt.datetime(2003, 3, 3),
]


def test_timestamp_difference_to_python():
    diff = _timestamp_difference()
    assert [x.value for x in diff.to_python()] == _EXPECTED
    assert isinstance(diff[0], t.Timespan)
    assert str(diff)


def test_timestamp_difference_to_list():
    diff = _timestamp_difference()
    assert diff.to_list() == [int(d / dt.timedelta(microseconds=1)) * 1000 for d in _EXPECTED]


def test_timestamp_difference_to_numpy():
    arr = _timestamp_difference().to_numpy()
    assert arr.dtype == "timedelta64[ns]"
    np.testing.assert_array_equal(arr, np.array(_EXPECTED, dtype="timedelta64[ns]"))


def test_timespan_vector_from_timedeltas():
    v = t.Vector([dt.timedelta(seconds=1), dt.timedelta(hours=2)], ray_type=t.Timespan)
    assert [x.value for x in v] == [dt.timedelta(seconds=1), dt.timedelta(hours=2)]
