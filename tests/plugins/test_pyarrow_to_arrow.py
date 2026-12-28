import datetime as dt
import gc
import sys
import uuid

import numpy as np
import pytest

from rayforce.errors import RayforceConversionError
from rayforce.plugins.pyarrow import from_arrow, to_arrow
from rayforce.types import (
    B8,
    F64,
    GUID,
    I16,
    I32,
    I64,
    U8,
    Date,
    List,
    String,
    Symbol,
    Table,
    Time,
    Timestamp,
    Vector,
)
from rayforce.types.null import Null

pytestmark = pytest.mark.plugin

UTC = dt.UTC


@pytest.fixture
def pyarrow():
    return pytest.importorskip("pyarrow")


def _utc(table, pa):
    """Arrow timestamps come back as tz=UTC: cast tz-naive input for comparison."""
    fields = [
        pa.field(f.name, pa.timestamp(f.type.unit, tz="UTC"))
        if pa.types.is_timestamp(f.type) and f.type.tz is None
        else f
        for f in table.schema
    ]
    return table.cast(pa.schema(fields))


def test_to_arrow_without_pyarrow_raises_import_error(monkeypatch):
    # Runs without pyarrow installed too: a None entry makes the import fail.
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    table = Table({"a": Vector(items=[1], ray_type=I64)})

    with pytest.raises(ImportError, match=r"rayforce-py\[parquet\]"):
        to_arrow(table)


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_wrong_type_raises():
    with pytest.raises(TypeError, match="Expected rayforce Table"):
        to_arrow({"a": [1, 2]})


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_invalid_timestamp_unit_raises():
    table = Table({"a": Vector(items=[1], ray_type=I64)})
    with pytest.raises(ValueError, match="timestamp_unit"):
        to_arrow(table, timestamp_unit="m")


def test_to_arrow_integers_keep_width_and_nulls(pyarrow):
    pa = pyarrow
    table = Table(
        {
            "u8": Vector(items=[0, 255, 7], ray_type=U8),
            "i16": Vector(items=[-32767, None, 32767], ray_type=I16),
            "i32": Vector(items=[-(2**31) + 1, 2**31 - 1, None], ray_type=I32),
            "i64": Vector(items=[None, -(2**63) + 1, 2**63 - 1], ray_type=I64),
        }
    )

    result = to_arrow(table)

    assert result.schema == pa.schema(
        [("u8", pa.uint8()), ("i16", pa.int16()), ("i32", pa.int32()), ("i64", pa.int64())]
    )
    assert result.to_pydict() == {
        "u8": [0, 255, 7],
        "i16": [-32767, None, 32767],
        "i32": [-(2**31) + 1, 2**31 - 1, None],
        "i64": [None, -(2**63) + 1, 2**63 - 1],
    }


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_sentinel_values_are_nulls():
    # The engine reads the minimum of a signed integer type and NaN as null
    # (and from_numpy marks them so), so Arrow gets a null, the same answer
    # the vector gives for that element.
    i32 = Vector.from_numpy(np.array([-(2**31), 1], dtype=np.int32))
    f64 = Vector.from_numpy(np.array([np.nan, 1.0]))
    assert i32[0] is Null
    assert f64[0] is Null

    result = to_arrow(Table({"i32": i32, "f64": f64}))

    assert result.column("i32").to_pylist() == [None, 1]
    assert result.column("f64").to_pylist() == [None, 1.0]


def test_to_arrow_bool_and_floats(pyarrow):
    pa = pyarrow
    table = Table(
        {
            "b": Vector(items=[True, False], ray_type=B8),
            "f32": Vector.from_numpy(np.array([1.5, -2.25], dtype=np.float32)),
            "f64": Vector(items=[0.1, None], ray_type=F64),
        }
    )

    result = to_arrow(table)

    assert result.schema.types == [pa.bool_(), pa.float32(), pa.float64()]
    assert result.to_pydict() == {"b": [True, False], "f32": [1.5, -2.25], "f64": [0.1, None]}


def test_to_arrow_strings_and_symbols(pyarrow):
    pa = pyarrow
    table = Table(
        {
            "s": Vector(items=["alpha", None, "ünïcödé"], ray_type=String),
            "sym": Vector(items=["AAPL", "MSFT", None], ray_type=Symbol),
        }
    )

    result = to_arrow(table)

    assert result.schema.types == [pa.string(), pa.string()]
    assert result.to_pydict() == {
        "s": ["alpha", None, "ünïcödé"],
        "sym": ["AAPL", "MSFT", None],
    }


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_symbols_round_trip_with_strings_as_symbols():
    table = Table({"sym": Vector(items=["a", "b", "a"], ray_type=Symbol)})

    back = from_arrow(to_arrow(table), strings_as_symbols=True)

    column = back.values()[0]
    assert all(isinstance(v, Symbol) for v in column)
    assert [v.value for v in column] == ["a", "b", "a"]


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_preserves_column_order():
    names = ["z", "a", "m", "b"]
    table = Table({n: Vector(items=[i], ray_type=I64) for i, n in enumerate(names)})

    assert to_arrow(table).column_names == names


def test_to_arrow_empty_typed_columns(pyarrow):
    pa = pyarrow
    table = Table(
        {
            "b": Vector(items=[], ray_type=B8),
            "u8": Vector(items=[], ray_type=U8),
            "i16": Vector(items=[], ray_type=I16),
            "i32": Vector(items=[], ray_type=I32),
            "i64": Vector(items=[], ray_type=I64),
            "f64": Vector(items=[], ray_type=F64),
            "s": Vector(items=[], ray_type=String),
            "sym": Vector(items=[], ray_type=Symbol),
            "d": Vector(items=[], ray_type=Date),
            "tm": Vector(items=[], ray_type=Time),
            "ts": Vector(items=[], ray_type=Timestamp),
        }
    )

    result = to_arrow(table)

    assert result.num_rows == 0
    assert result.schema == pa.schema(
        [
            ("b", pa.bool_()),
            ("u8", pa.uint8()),
            ("i16", pa.int16()),
            ("i32", pa.int32()),
            ("i64", pa.int64()),
            ("f64", pa.float64()),
            ("s", pa.string()),
            ("sym", pa.string()),
            ("d", pa.date32()),
            ("tm", pa.time32("ms")),
            ("ts", pa.timestamp("ns", tz="UTC")),
        ]
    )


def test_to_arrow_dates(pyarrow):
    pa = pyarrow
    dates = [
        dt.date(2024, 2, 29),
        None,
        dt.date(1960, 1, 1),
        dt.date(1, 1, 1),
        dt.date(9999, 12, 31),
    ]
    table = Table({"d": Vector(items=dates, ray_type=Date)})

    result = to_arrow(table)

    assert result.schema.types == [pa.date32()]
    assert result.column("d").to_pylist() == dates


def test_to_arrow_times(pyarrow):
    pa = pyarrow
    times = [dt.time(0), dt.time(23, 59, 59, 999000), None, dt.time(12, 30, 0, 5000)]
    table = Table({"tm": Vector(items=times, ray_type=Time)})

    result = to_arrow(table)

    assert result.schema.types == [pa.time32("ms")]
    assert result.column("tm").to_pylist() == times


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_time_outside_one_day_is_rejected():
    over_a_day = Vector.from_numpy(np.array([25 * 3600 * 1000], dtype="timedelta64[ms]"))

    with pytest.raises(RayforceConversionError, match="time of day"):
        to_arrow(Table({"tm": over_a_day}))


@pytest.mark.parametrize(
    ("unit", "values"),
    [
        ("s", [dt.datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC), dt.datetime(1969, 7, 20, tzinfo=UTC)]),
        ("ms", [dt.datetime(2024, 1, 2, 3, 4, 5, 6000, tzinfo=UTC)]),
        ("us", [dt.datetime(1999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)]),
        ("ns", [dt.datetime(2000, 1, 1, tzinfo=UTC), dt.datetime(1970, 1, 1, tzinfo=UTC)]),
    ],
)
def test_to_arrow_timestamp_units(pyarrow, unit, values):
    pa = pyarrow
    table = Table({"ts": Vector(items=[*values, None], ray_type=Timestamp)})

    result = to_arrow(table, timestamp_unit=unit)

    assert result.schema.types == [pa.timestamp(unit, tz="UTC")]
    assert result.column("ts").to_pylist() == [*values, None]


def _ns_timestamps(*values):
    return Vector.from_numpy(np.array(values, dtype="datetime64[ns]"))


def test_to_arrow_nanosecond_values(pyarrow):
    pa = pyarrow
    table = Table({"ts": _ns_timestamps(1_700_000_000_123_456_789, "NaT")})

    result = to_arrow(table)

    assert result.column("ts").cast(pa.int64()).to_pylist() == [1_700_000_000_123_456_789, None]


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_rejects_timestamp_truncation():
    table = Table({"ts": _ns_timestamps(1_700_000_000_123_456_789)})

    with pytest.raises(RayforceConversionError, match="truncate"):
        to_arrow(table, timestamp_unit="us")


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_rejects_nanosecond_overflow():
    # Rayforce counts ns from 2000-01-01 and reaches past Arrow's ns limit
    # (2262-04-11); a coarser unit represents the same instant exactly.
    late = dt.datetime(2262, 6, 1, tzinfo=UTC)
    table = Table({"ts": Vector(items=[late], ray_type=Timestamp)})

    with pytest.raises(RayforceConversionError, match="out of range"):
        to_arrow(table)

    assert to_arrow(table, timestamp_unit="us").column("ts").to_pylist() == [late]


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_rejects_guid_column():
    table = Table({"g": Vector(items=[uuid.uuid4()], ray_type=GUID)})

    with pytest.raises(RayforceConversionError, match="'g'"):
        to_arrow(table)


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_rejects_mixed_list_column():
    table = Table({"a": Vector(items=[1, 2], ray_type=I64), "l": List([1, "x"])})

    with pytest.raises(RayforceConversionError, match="'l'"):
        to_arrow(table)


@pytest.mark.parametrize("unit", ["s", "ms", "us", "ns"])
def test_arrow_round_trip(pyarrow, unit):
    pa = pyarrow
    original = pa.table(
        {
            "b": pa.array([True, False, True], pa.bool_()),
            "u8": pa.array([0, 128, 255], pa.uint8()),
            "i16": pa.array([-5, None, 32767], pa.int16()),
            "i32": pa.array([None, 2**31 - 1, -7], pa.int32()),
            "i64": pa.array([2**62, -1, None], pa.int64()),
            "f64": pa.array([1.25, None, -0.5], pa.float64()),
            "s": pa.array(["x", "yy", None], pa.string()),
            "d": pa.array([dt.date(2024, 1, 1), None, dt.date(1950, 6, 15)], pa.date32()),
            "tm": pa.array([0, 86_399_999, None], pa.time32("ms")),
            "ts": pa.array([0, None, -86_400], pa.timestamp("s")).cast(pa.timestamp(unit)),
        }
    )

    result = to_arrow(from_arrow(original), timestamp_unit=unit)

    assert result.equals(_utc(original, pa))


def test_arrow_round_trip_tz_aware_timestamp(pyarrow):
    pa = pyarrow
    original = pa.table({"ts": pa.array([1_000, None], pa.timestamp("ms", tz="UTC"))})

    assert to_arrow(from_arrow(original), timestamp_unit="ms").equals(original)


# --- Ownership: results must not alias the source's memory ------------------


@pytest.mark.usefixtures("pyarrow")
def test_to_arrow_result_survives_source_destruction_and_reuse():
    n = 4_096
    ints = [None if i % 7 == 0 else i for i in range(n)]
    strs = ["" if i % 5 == 0 else None if i % 3 == 0 else f"s{i}" for i in range(n)]
    source = Table(
        {
            "i64": Vector(items=ints, ray_type=I64),
            "f64": Vector.from_numpy(np.arange(n, dtype=np.float64) / 4),
            "s": Vector(items=strs, ray_type=String),
            "ts": _ns_timestamps(*range(0, n * 1_000, 1_000)),
        }
    )
    result = to_arrow(source)
    expected = result.to_pydict()

    del source
    gc.collect()
    # Same-shaped vectors with other values, so a freed block that the result
    # still pointed into would be reused and overwritten.
    churn = [
        Table(
            {
                "i64": Vector.from_numpy(np.full(n, -1, dtype=np.int64)),
                "f64": Vector.from_numpy(np.full(n, -1.0)),
                "s": Vector(items=["zzzz"] * n, ray_type=String),
                "ts": _ns_timestamps(*([-1] * n)),
            }
        )
        for _ in range(8)
    ]

    result.validate(full=True)
    assert result.to_pydict() == expected
    assert result.column("i64").null_count == len([v for v in ints if v is None])
    assert len(churn) == 8  # kept alive while the result is read


def test_from_arrow_result_survives_arrow_source_release(pyarrow):
    pa = pyarrow
    n = 50_000
    baseline = pa.total_allocated_bytes()
    # Non-empty strings only: Rayforce stores a zero-length string as its null,
    # so "" would read back as None regardless of buffer lifetime (see the
    # null contract tests below).
    source = pa.table(
        {
            "i64": pa.array([None if i % 11 == 0 else i for i in range(n)], pa.int64()),
            "s": pa.array([f"w{i}" if i % 2 else f"v{i}" for i in range(n)], pa.string()),
        }
    )
    source_bytes = pa.total_allocated_bytes() - baseline
    converted = from_arrow(source)
    before_release = to_arrow(converted)
    held = pa.total_allocated_bytes()

    del source
    gc.collect()
    # The Arrow buffers are really released (Rayforce copied, it holds no
    # reference to them) ...
    assert held - pa.total_allocated_bytes() > source_bytes // 2
    # ... and reallocating them with other bytes does not change the copy.
    churn = pa.table(
        {
            "i64": pa.array(np.full(n, -9, dtype=np.int64)),
            "s": pa.array(["xxxxxxx"] * n, pa.string()),
        }
    )

    back = to_arrow(converted)
    assert back.equals(before_release)
    assert back.column("i64").null_count == len(range(0, n, 11))
    assert back.column("i64")[1].as_py() == 1
    assert back.column("i64")[n - 1].as_py() == n - 1
    assert back.column("s")[0].as_py() == "v0"
    assert back.column("s")[1].as_py() == "w1"
    assert back.column("s")[n - 1].as_py() == f"w{n - 1}"
    assert back.column("s").null_count == 0
    assert churn.num_rows == n


# --- Null vs empty string ---------------------------------------------------
# Rayforce has one "missing string" state: a zero-length payload is the null
# (core ray_vec_is_null for STR/SYM). Arrow's "" and null therefore both come
# back as null; any string with at least one byte stays a non-null value.


@pytest.mark.parametrize("ray_type", [String, Symbol], ids=["String", "Symbol"])
def test_to_arrow_exports_empty_string_as_null(pyarrow, ray_type):
    pa = pyarrow
    table = Table({"s": Vector(items=["", None, "x", ""], ray_type=ray_type)})

    column = to_arrow(table).column("s")

    assert column.type == pa.string()
    assert column.to_pylist() == [None, None, "x", None]
    assert column.null_count == 3


@pytest.mark.parametrize("ray_type", [String, Symbol], ids=["String", "Symbol"])
def test_to_arrow_keeps_non_empty_blank_strings(pyarrow, ray_type):
    table = Table({"s": Vector(items=[" ", "\x00", "\t", "a"], ray_type=ray_type)})

    column = to_arrow(table).column("s")

    assert column.to_pylist() == [" ", "\x00", "\t", "a"]
    assert column.null_count == 0


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["", ""], [None, None]),
        ([None, None], [None, None]),
        (["", None, "a"], [None, None, "a"]),
    ],
    ids=["all-empty", "all-null", "mixed"],
)
def test_string_empty_round_trips_as_null(pyarrow, values, expected):
    pa = pyarrow
    original = pa.table({"s": pa.array(values, pa.string())})

    result = to_arrow(from_arrow(original))

    assert result.column("s").null_count == expected.count(None)
    assert result.equals(pa.table({"s": pa.array(expected, pa.string())}))


@pytest.mark.parametrize(
    "values",
    [[" ", None, "a"], ["\x00", " "], ["b"]],
    ids=["space-and-null", "nul-and-space", "single"],
)
def test_string_non_empty_round_trip_is_exact(pyarrow, values):
    pa = pyarrow
    original = pa.table({"s": pa.array(values, pa.string())})

    result = to_arrow(from_arrow(original))

    assert result.column("s").null_count == values.count(None)
    assert result.equals(original)


# --- Zero rows --------------------------------------------------------------


def test_to_arrow_zero_rows_is_valid_and_concatenable(pyarrow):
    pa = pyarrow
    columns = {
        "i64": (I64, [1, None]),
        "f64": (F64, [0.5, None]),
        "s": (String, ["", None]),
        "ts": (Timestamp, [dt.datetime(2024, 1, 1, tzinfo=UTC), None]),
    }
    empty = to_arrow(Table({k: Vector(items=[], ray_type=rt) for k, (rt, _) in columns.items()}))
    full = to_arrow(Table({k: Vector(items=v, ray_type=rt) for k, (rt, v) in columns.items()}))

    empty.validate(full=True)
    assert empty.num_rows == 0
    assert all(c.null_count == 0 for c in empty.columns)
    assert empty.schema == full.schema
    assert pa.concat_tables([empty, full, empty]).equals(full)


@pytest.mark.usefixtures("pyarrow")
def test_from_arrow_rejects_zero_row_to_arrow_output():
    empty = to_arrow(Table({"s": Vector(items=[], ray_type=String)}))

    with pytest.raises(ValueError, match="Cannot convert empty Table"):
        from_arrow(empty)
