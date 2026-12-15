import datetime as dt

import numpy as np
import pytest

from rayforce import errors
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


# --- Review follow-ups on #25 -------------------------------------------------


def _timestamp_difference_with_null() -> t.Vector:
    start = t.Vector([dt.datetime(2001, 1, 1), None, dt.datetime(2003, 3, 3)], ray_type=t.Timestamp)
    end = t.Vector(
        [dt.datetime(2001, 1, 2), dt.datetime(2002, 2, 2), dt.datetime(2003, 3, 4)],
        ray_type=t.Timestamp,
    )
    return end - start


def test_timestamp_difference_null_reads_as_null():
    # TYPE_TIMESPAN (16) is above TYPE_STR, so __getitem__ used to skip the
    # null check and box the sentinel as a ~-106751-day timedelta.
    diff = _timestamp_difference_with_null()
    assert diff[1] is t.Null
    assert [x is t.Null for x in diff] == [False, True, False]
    assert diff.to_python()[1] is t.Null
    assert diff.to_list()[1] is t.Null
    assert diff[0].value == dt.timedelta(days=1)
    assert "-106751" not in str(diff)


def test_timestamp_difference_null_to_numpy_is_nat():
    arr = _timestamp_difference_with_null().to_numpy()
    assert arr.dtype == "timedelta64[ns]"
    assert np.isnat(arr[1])
    assert arr[0] == np.timedelta64(86_400_000_000_000, "ns")


def test_timespan_vector_with_none_item():
    v = t.Vector([dt.timedelta(seconds=1), None], ray_type=t.Timespan)
    assert v[1] is t.Null
    assert v[0].value == dt.timedelta(seconds=1)


def test_timespan_largest_timedelta_in_range():
    # int64 nanoseconds cover +/-106751 days 23:47:16.854775(807); the
    # microsecond-aligned extremes must convert exactly.
    hi = dt.timedelta(days=106751, seconds=85636, microseconds=854775)
    lo = -hi
    assert t.Timespan(hi).to_nanos() == 9_223_372_036_854_775_000
    assert t.Timespan(lo).to_nanos() == -9_223_372_036_854_775_000
    assert t.Timespan(hi).value == hi
    assert t.Timespan(lo).value == lo


@pytest.mark.parametrize(
    "value",
    [
        dt.timedelta(days=200_000),
        dt.timedelta(days=-200_000),
        dt.timedelta(days=106751, seconds=85636, microseconds=854776),
        -dt.timedelta(days=106751, seconds=85636, microseconds=854776),
        dt.timedelta.max,
        dt.timedelta.min,
    ],
)
def test_timespan_out_of_range_timedelta_raises(value):
    with pytest.raises(OverflowError):
        t.Timespan(value)


def test_timespan_vector_out_of_range_timedelta_raises():
    with pytest.raises(OverflowError):
        t.Vector([dt.timedelta(days=1), dt.timedelta(days=200_000)], ray_type=t.Timespan)


@pytest.mark.parametrize(
    ("nanos", "expected"),
    [
        (1, dt.timedelta(0)),
        (-1, dt.timedelta(0)),
        (999, dt.timedelta(0)),
        (-999, dt.timedelta(0)),
        (1_999, dt.timedelta(microseconds=1)),
        (-1_999, dt.timedelta(microseconds=-1)),
        (-1_000, dt.timedelta(microseconds=-1)),
    ],
)
def test_timespan_sub_microsecond_truncates_toward_zero(nanos, expected):
    span = t.Timespan(nanos)
    assert span.value == expected
    assert span.to_nanos() == nanos


def test_timespan_numpy_round_trip_keeps_nanos_and_nat():
    arr = np.array([1, -1_500, "NaT", 3 * 365 * 86_400 * 10**9], dtype="timedelta64[ns]")
    v = t.Vector.from_numpy(arr, ray_type=t.Timespan)
    assert v[0].to_nanos() == 1
    assert v[1].to_nanos() == -1_500
    assert v[2] is t.Null
    back = v.to_numpy()
    assert back.dtype == "timedelta64[ns]"
    np.testing.assert_array_equal(back, arr)


def test_timespan_from_numpy_coarser_unit():
    arr = np.array([90, "NaT"], dtype="timedelta64[s]")
    v = t.Vector.from_numpy(arr, ray_type=t.Timespan)
    assert v[0].value == dt.timedelta(seconds=90)
    assert v[1] is t.Null


_I64_MAX = 2**63 - 1


@pytest.mark.parametrize(
    ("values", "unit"),
    [
        ([106_752], "D"),
        ([-106_752], "D"),
        ([2**47], "D"),
        ([-(2**47)], "D"),
        ([1, 2**47], "D"),  # one bad element rejects the whole array
        ([53_376], "2D"),  # unit multiplier: 2 * 53_376 = 106_752 days
        ([2**40], "W"),
        ([9_223_372_036_854_776], "us"),
        ([-9_223_372_036_854_776], "us"),
    ],
)
def test_timespan_from_numpy_out_of_range_raises(values, unit):
    # Regression: the cast to timedelta64[ns] ran before any range check, so
    # numpy < 2.5 wrapped these silently (2**47 days even became NaT/null).
    arr = np.array(values, dtype=f"timedelta64[{unit}]")
    with pytest.raises(OverflowError):
        t.Vector.from_numpy(arr, ray_type=t.Timespan)


def test_timespan_from_numpy_range_boundaries():
    days = t.Vector.from_numpy(
        np.array([106_751, -106_751, "NaT"], dtype="timedelta64[D]"), ray_type=t.Timespan
    )
    assert days[0].to_nanos() == 106_751 * 86_400 * 10**9
    assert days[1].to_nanos() == -106_751 * 86_400 * 10**9
    assert days[2] is t.Null

    doubled = t.Vector.from_numpy(np.array([53_375], dtype="timedelta64[2D]"), ray_type=t.Timespan)
    assert doubled[0].to_nanos() == 106_750 * 86_400 * 10**9

    micros = t.Vector.from_numpy(
        np.array([9_223_372_036_854_775, -9_223_372_036_854_775], dtype="timedelta64[us]"),
        ray_type=t.Timespan,
    )
    assert micros.to_list() == [9_223_372_036_854_775_000, -9_223_372_036_854_775_000]

    # int64 max and -int64 max are valid; int64 min is NaT, kept as null.
    nanos = t.Vector.from_numpy(
        np.array([_I64_MAX, -_I64_MAX, "NaT"], dtype="timedelta64[ns]"), ray_type=t.Timespan
    )
    assert nanos[0].to_nanos() == _I64_MAX
    assert nanos[1].to_nanos() == -_I64_MAX
    assert nanos[2] is t.Null
    np.testing.assert_array_equal(
        nanos.to_numpy(), np.array([_I64_MAX, -_I64_MAX, "NaT"], dtype="timedelta64[ns]")
    )


@pytest.mark.parametrize(
    ("values", "unit", "expected"),
    [
        # Sub-nanosecond values round toward negative infinity, as numpy's
        # astype("timedelta64[ns]") does.
        ([999, 1_000, 1_499, -1, -1_000, -1_001], "ps", [0, 1, 1, -1, -1, -2]),
        ([1, -1], "1500ps", [1, -2]),
        ([1_999_999, -1], "fs", [1, -1]),
        ([-_I64_MAX], "ps", [-(_I64_MAX // 1000) - 1]),
    ],
)
def test_timespan_from_numpy_fractional_nanos_floor(values, unit, expected):
    v = t.Vector.from_numpy(np.array(values, dtype=f"timedelta64[{unit}]"), ray_type=t.Timespan)
    assert v.to_list() == expected


def test_timespan_from_numpy_fractional_keeps_nat():
    v = t.Vector.from_numpy(np.array([1_500, "NaT"], dtype="timedelta64[ps]"), ray_type=t.Timespan)
    assert v[0].to_nanos() == 1
    assert v[1] is t.Null


@pytest.mark.parametrize("unit", ["Y", "M"])
def test_timespan_from_numpy_rejects_calendar_units(unit):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(np.array([1], dtype=f"timedelta64[{unit}]"), ray_type=t.Timespan)


@pytest.mark.parametrize("unit", ["ns", "us", "2D", "1500ps"])
@pytest.mark.parametrize("order", ["<", ">"])
def test_timespan_from_numpy_byte_order_matches_native(order, unit):
    # Regression: the raw int64 view ignored byte order, so in the opposite
    # order 128 ns (0x80 in the low byte) read back as int64 min, i.e. NaT, and
    # NaT read back as 128. One of "<" / ">" is always the non-native order.
    values = [1, 128, "NaT", -1, -128, 3_600]
    native = np.array(values, dtype=f"timedelta64[{unit}]")
    swapped = native.astype(np.dtype(f"{order}m8[{unit}]"))
    assert np.datetime_data(swapped.dtype) == np.datetime_data(native.dtype)

    expected = t.Vector.from_numpy(native, ray_type=t.Timespan)
    got = t.Vector.from_numpy(swapped, ray_type=t.Timespan)
    assert got.to_list() == expected.to_list()
    assert got[2] is t.Null
    assert got[1] is not t.Null
    np.testing.assert_array_equal(got.to_numpy(), expected.to_numpy())


def test_timespan_from_numpy_non_native_values():
    other = ">" if np.little_endian else "<"  # the non-native byte order
    v = t.Vector.from_numpy(
        np.array([1, 128, "NaT", -5], dtype=f"{other}m8[ns]"), ray_type=t.Timespan
    )
    assert v[0].to_nanos() == 1
    assert v[1].to_nanos() == 128
    assert v[2] is t.Null
    assert v[3].to_nanos() == -5

    scaled = t.Vector.from_numpy(np.array([3, -1], dtype=f"{other}m8[2D]"), ray_type=t.Timespan)
    assert scaled.to_list() == [6 * 86_400 * 10**9, -2 * 86_400 * 10**9]


def test_timespan_from_numpy_non_native_out_of_range_raises():
    other = ">" if np.little_endian else "<"  # the non-native byte order
    with pytest.raises(OverflowError):
        # 2**56 days is out of range; misread with swapped bytes it was 1 day.
        t.Vector.from_numpy(np.array([2**56], dtype=f"{other}m8[D]"), ray_type=t.Timespan)


def test_from_numpy_timedelta_default_time_unchanged_for_ns():
    # The range check is Timespan-only; the default Time path is as before.
    v = t.Vector.from_numpy(np.array([1_500_000_000], dtype="timedelta64[ns]"))
    assert isinstance(v[0], t.Time)
    assert v[0].value == dt.time(0, 0, 1, 500_000)


def test_timestamp_difference_numpy_round_trip():
    diff = _timestamp_difference()
    back = t.Vector.from_numpy(diff.to_numpy(), ray_type=t.Timespan)
    assert back.to_list() == diff.to_list()


def test_from_numpy_timedelta_default_is_still_time():
    # Backward compatibility: without ray_type, timedelta64 keeps mapping to Time.
    v = t.Vector.from_numpy(np.array([3_600_000], dtype="timedelta64[ms]"))
    assert isinstance(v[0], t.Time)


def test_table_with_timespan_column():
    start = t.Vector([dt.datetime(2001, 1, 1), dt.datetime(2002, 2, 2)], ray_type=t.Timestamp)
    end = t.Vector([dt.datetime(2001, 1, 2), dt.datetime(2002, 2, 3)], ray_type=t.Timestamp)
    table = t.Table.from_dict({"start": start, "end": end, "difference": end - start})
    assert str(table)
    column = table.at_column("difference")
    assert [x.value for x in column] == [dt.timedelta(days=1), dt.timedelta(days=1)]
    assert column.to_numpy().dtype == "timedelta64[ns]"


# --- Non-contiguous layouts (reversed / strided) ------------------------------

_US_EDGE = 9_223_372_036_854_775  # largest whole-microsecond Timespan magnitude

_LAYOUTS = {
    "reversed": lambda a: a[::-1],
    "strided": lambda a: a[::2],
    "reversed_strided": lambda a: a[::-3],
}


@pytest.mark.parametrize("layout", sorted(_LAYOUTS))
@pytest.mark.parametrize("order", ["<", ">"])
def test_timespan_from_numpy_non_contiguous_matches_contiguous(order, layout):
    # One of "<" / ">" is always the non-native order, so every layout is also
    # exercised with swapped bytes. NaT and the +/- microsecond edge values
    # land in each view: strided picks indexes 0,2,4,6,8 and reversed_strided
    # picks 9,6,3,0, so the edges sit at 0 and 6 and NaT at 2 and 3.
    values = [_US_EDGE, 1, "NaT", "NaT", 128, -1, -_US_EDGE, 3_600, 0, -128]
    base = np.array(values, dtype=f"{order}m8[us]")
    view = _LAYOUTS[layout](base)
    assert not view.flags.c_contiguous
    contiguous = np.ascontiguousarray(view).astype("=m8[us]")
    assert contiguous.flags.c_contiguous and contiguous.dtype.isnative
    picked = contiguous.view(np.int64).tolist()
    assert _US_EDGE in picked and -_US_EDGE in picked
    assert np.isnat(contiguous).any()

    got = t.Vector.from_numpy(view, ray_type=t.Timespan)
    expected = t.Vector.from_numpy(contiguous, ray_type=t.Timespan)
    assert got.to_list() == expected.to_list()

    raw = contiguous.view(np.int64)
    nat = np.isnat(contiguous)
    assert nat.any() and (~nat).any()
    for i, (is_nat, us) in enumerate(zip(nat.tolist(), raw.tolist(), strict=True)):
        if is_nat:
            assert got[i] is t.Null
        else:
            assert got[i] is not t.Null
            assert got[i].to_nanos() == us * 1000

    back = got.to_numpy()
    assert back.dtype == "timedelta64[ns]"
    np.testing.assert_array_equal(back, contiguous.astype("m8[ns]"))


@pytest.mark.parametrize("layout", sorted(_LAYOUTS))
@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("sign", [1, -1])
def test_timespan_from_numpy_non_contiguous_overflow_raises(order, layout, sign):
    # Out-of-range values sit at indexes 0 and 9; every view keeps at least one.
    values = [sign * (_US_EDGE + 1), 1, "NaT", 2, 3, 4, "NaT", 5, 6, sign * (_US_EDGE + 1)]
    view = _LAYOUTS[layout](np.array(values, dtype=f"{order}m8[us]"))
    assert not view.flags.c_contiguous
    with pytest.raises(OverflowError):
        t.Vector.from_numpy(view, ray_type=t.Timespan)


@pytest.mark.parametrize("order", ["<", ">"])
def test_timespan_from_numpy_strided_skips_out_of_range_neighbours(order):
    # Only the selected elements are converted: out-of-range values at the
    # skipped positions of the parent buffer must not raise.
    base = np.array(
        [_US_EDGE, _US_EDGE + 1, "NaT", -(_US_EDGE + 1), -_US_EDGE, 2**62],
        dtype=f"{order}m8[us]",
    )
    v = t.Vector.from_numpy(base[::2], ray_type=t.Timespan)
    assert v.to_list()[0] == _US_EDGE * 1000
    assert v[1] is t.Null
    assert v.to_list()[2] == -_US_EDGE * 1000
