import datetime as dt

import pytest

from rayforce.plugins.errors import PDDataFrameConversionError
from rayforce.plugins.pandas import from_pandas
from rayforce.types import B8, F64, I16, I32, I64, U8, Date, Symbol, Timestamp
from rayforce.types.null import Null
from tests.helpers.assertions import (
    assert_column_values,
    assert_contains_columns,
    assert_table_shape,
)

pytestmark = pytest.mark.plugin


@pytest.fixture
def pandas():
    try:
        import pandas as pd

        return pd
    except ImportError:
        pytest.skip("pandas is not installed")


def test_from_pandas_basic_types(pandas):
    df = pandas.DataFrame(
        {
            "bool_col": [True, False, True],
            "int8_col": pandas.array([1, 2, 3], dtype="int8"),
            "int16_col": pandas.array([100, 200, 300], dtype="int16"),
            "int32_col": pandas.array([1000, 2000, 3000], dtype="int32"),
            "int64_col": pandas.array([10000, 20000, 30000], dtype="int64"),
            "float32_col": pandas.array([1.5, 2.5, 3.5], dtype="float32"),
            "float64_col": pandas.array([10.5, 20.5, 30.5], dtype="float64"),
            "string_col": ["a", "b", "c"],
            "object_col": ["x", "y", "z"],
        }
    )

    table = from_pandas(df)

    assert_table_shape(table, rows=3, cols=9)
    assert_contains_columns(
        table,
        [
            "bool_col",
            "int8_col",
            "int16_col",
            "int32_col",
            "int64_col",
            "float32_col",
            "float64_col",
            "string_col",
            "object_col",
        ],
    )


def test_from_pandas_boolean_type(pandas):
    df = pandas.DataFrame({"bool_col": [True, False, True]})
    table = from_pandas(df)

    values = table.values()
    assert all(isinstance(v, B8) for v in values[0])
    assert_column_values(table, "bool_col", [True, False, True])


def test_from_pandas_integer_types(pandas):
    df = pandas.DataFrame(
        {
            "int8": pandas.array([1, 2, 3], dtype="int8"),
            "int16": pandas.array([100, 150, 200], dtype="int16"),
            "int32": pandas.array([1000, 1500, 2000], dtype="int32"),
            "int64": pandas.array([10000, 15000, 20000], dtype="int64"),
            "int_plain": [5, 6, 7],  # Default int (usually int64)
        }
    )

    table = from_pandas(df)
    values = table.values()

    # Type inference checks: int8 -> I16, int16 -> I16, int32 -> I32, int64 -> I64
    assert all(isinstance(v, I16) for v in values[0])  # int8 -> I16
    assert all(isinstance(v, I16) for v in values[1])  # int16 -> I16
    assert all(isinstance(v, I32) for v in values[2])  # int32 -> I32
    assert all(isinstance(v, I64) for v in values[3])  # int64 -> I64
    assert all(isinstance(v, I64) for v in values[4])  # plain int -> I64

    assert_column_values(table, "int8", [1, 2, 3])
    assert_column_values(table, "int16", [100, 150, 200])
    assert_column_values(table, "int32", [1000, 1500, 2000])
    assert_column_values(table, "int64", [10000, 15000, 20000])


def test_from_pandas_float_types(pandas):
    df = pandas.DataFrame(
        {
            "float32": pandas.array([1.5, 2.5, 3.5], dtype="float32"),
            "float64": pandas.array([10.5, 20.5, 30.5], dtype="float64"),
            "float_plain": [5.5, 6.5, 7.5],
        }
    )

    table = from_pandas(df)
    values = table.values()

    for vector in values:
        assert all(isinstance(v, F64) for v in vector)

    assert_column_values(table, "float32", [1.5, 2.5, 3.5])
    assert_column_values(table, "float64", [10.5, 20.5, 30.5])
    assert_column_values(table, "float_plain", [5.5, 6.5, 7.5])


def test_from_pandas_string_types(pandas):
    df = pandas.DataFrame(
        {
            "string_col": pandas.array(["a", "b", "c"], dtype="string"),
            "object_col": ["x", "y", "z"],
            "str_python": pandas.array(["foo", "bar", "baz"], dtype="string"),
        }
    )

    table = from_pandas(df)
    values = table.values()

    for vector in values:
        assert all(isinstance(v, Symbol) for v in vector)

    assert_column_values(table, "string_col", ["a", "b", "c"])
    assert_column_values(table, "object_col", ["x", "y", "z"])
    assert_column_values(table, "str_python", ["foo", "bar", "baz"])


def test_from_pandas_datetime_types(pandas):
    dates = [dt.date(2023, 1, 1), dt.date(2023, 1, 2), dt.date(2023, 1, 3)]
    datetimes = [
        dt.datetime(2023, 1, 1, 12, 0, 0),
        dt.datetime(2023, 1, 2, 12, 0, 0),
        dt.datetime(2023, 1, 3, 12, 0, 0),
    ]

    datetime_series = pandas.to_datetime(datetimes)
    if hasattr(datetime_series, "tz") and datetime_series.tz is not None:
        datetime_series = datetime_series.tz_localize(None)
    elif hasattr(datetime_series, "dt") and datetime_series.dt.tz is not None:
        datetime_series = datetime_series.dt.tz_localize(None)

    df = pandas.DataFrame(
        {
            "date_col": dates,
            "datetime_col": datetime_series,
        }
    )

    table = from_pandas(df)
    values = table.values()

    # Type inference checks
    assert all(isinstance(v, Date) for v in values[0] if v is not None)
    assert all(isinstance(v, Timestamp) for v in values[1] if v is not None)

    assert_column_values(table, "date_col", dates)
    assert_table_shape(table, rows=3, cols=2)


def test_from_pandas_with_nulls(pandas):
    df = pandas.DataFrame(
        {
            "int_col": [1, None, 3],
            "float_col": [1.5, float("nan"), 3.5],
            "string_col": ["a", None, "c"],
            "bool_col": [True, None, False],
        }
    )

    table = from_pandas(df)
    values = table.values()

    # Null handling for int column
    assert values[0][0].value == 1
    assert values[0][1] == Null
    assert values[0][2].value == 3

    # Null handling for float column
    assert values[1][0].value == 1.5
    assert values[1][1] == Null
    assert values[1][2].value == 3.5


def test_from_pandas_all_null_object_column(pandas):
    # #L8: an entirely-null object column must convert without crashing.
    df = pandas.DataFrame({"a": [None, None, None], "b": [1, 2, 3]})
    table = from_pandas(df)
    assert_table_shape(table, rows=3, cols=2)


def test_from_pandas_datetime_with_nat(pandas):
    datetime_series = pandas.to_datetime(["2023-01-01", None, "2023-01-03"])
    if hasattr(datetime_series, "tz") and datetime_series.tz is not None:
        datetime_series = datetime_series.tz_localize(None)
    elif hasattr(datetime_series, "dt") and datetime_series.dt.tz is not None:
        datetime_series = datetime_series.dt.tz_localize(None)

    df = pandas.DataFrame({"datetime_col": datetime_series})

    table = from_pandas(df)
    values = table.values()

    assert values[0][0].value is not None
    assert values[0][2].value is not None


def test_from_pandas_empty_dataframe_raises(pandas):
    df = pandas.DataFrame()

    with pytest.raises(ValueError, match="Cannot convert empty DataFrame"):
        from_pandas(df)


def test_from_pandas_wrong_type_raises():
    with pytest.raises(TypeError, match="Expected pandas.DataFrame"):
        from_pandas("not a dataframe")


def test_from_pandas_missing_dependency(monkeypatch):
    import sys

    from rayforce.plugins import pandas as pandas_module

    original_pandas = sys.modules.get("pandas")
    if "pandas" in sys.modules:
        del sys.modules["pandas"]

    original_import = __import__

    def mock_import(name, *args, **kwargs):
        if name == "pandas":
            raise ImportError("No module named 'pandas'")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", mock_import)

    import importlib

    importlib.reload(pandas_module)

    from rayforce.plugins.pandas import from_pandas

    class MockDF:
        pass

    with pytest.raises(ImportError, match="pandas is required"):
        from_pandas(MockDF())

    # Restore original pandas if it existed
    if original_pandas:
        sys.modules["pandas"] = original_pandas


def test_from_pandas_dtype_kind_inference(pandas):
    df = pandas.DataFrame(
        {
            "bool_kind": [True, False, True],
            "int_kind": [1, 2, 3],
            "float_kind": [1.5, 2.5, 3.5],
            "object_kind": ["a", "b", "c"],
        }
    )

    table = from_pandas(df)
    values = table.values()

    assert all(isinstance(v, B8) for v in values[0])  # bool kind
    assert all(isinstance(v, I64) for v in values[1])  # int kind
    assert all(isinstance(v, F64) for v in values[2])  # float kind
    assert all(isinstance(v, Symbol) for v in values[3])  # object kind


def test_from_pandas_mixed_types(pandas):
    df = pandas.DataFrame(
        {
            "id": [1, 2, 3, 4, 5],
            "name": ["Alice", "Bob", "Charlie", "Diana", "Eve"],
            "age": [25, 30, 35, 28, 32],
            "salary": [50000.0, 60000.0, 70000.0, 55000.0, 65000.0],
            "active": [True, True, False, True, False],
            "hire_date": pandas.to_datetime(
                ["2020-01-01", "2019-06-15", "2018-03-20", "2021-09-10", "2017-12-05"],
            ),
        }
    )

    table = from_pandas(df)

    assert_table_shape(table, rows=5, cols=6)

    values = table.values()
    assert all(isinstance(v, I64) for v in values[0])  # id
    assert all(isinstance(v, Symbol) for v in values[1])  # name
    assert all(isinstance(v, I64) for v in values[2])  # age
    assert all(isinstance(v, F64) for v in values[3])  # salary
    assert all(isinstance(v, B8) for v in values[4])  # active
    assert all(isinstance(v, Timestamp) for v in values[5])  # hire_date


def test_from_pandas_large_dataframe(pandas):
    n_rows = 1000
    df = pandas.DataFrame(
        {
            "id": range(n_rows),
            "value": [float(i) * 1.5 for i in range(n_rows)],
            "label": [f"item_{i}" for i in range(n_rows)],
        }
    )

    table = from_pandas(df)

    assert_table_shape(table, rows=n_rows, cols=3)

    values = table.values()
    assert values[0][0].value == 0
    assert values[0][-1].value == n_rows - 1


def test_from_pandas_single_column(pandas):
    df = pandas.DataFrame({"single_col": [1, 2, 3, 4, 5]})

    table = from_pandas(df)
    assert_table_shape(table, rows=5, cols=1)


def test_from_pandas_single_row(pandas):
    df = pandas.DataFrame(
        {
            "id": [1],
            "name": ["Alice"],
            "value": [10.5],
        }
    )

    table = from_pandas(df)
    assert_table_shape(table, rows=1, cols=3)


def test_from_pandas_unsigned_ints(pandas):
    # Unsigned columns used to fall through to Symbol and crash the converter
    # with a TypeError. They now widen to a signed type wide enough to hold
    # every value without wrapping: uint8 -> U8, uint16 -> I32, uint32 -> I64
    # (mirrors the pyarrow plugin).
    df = pandas.DataFrame(
        {
            "u8": pandas.array([0, 200, 255], dtype="uint8"),
            "u16": pandas.array([0, 40000, 65535], dtype="uint16"),
            "u32": pandas.array([0, 3_000_000_000, 4_294_967_295], dtype="uint32"),
            "u64": pandas.array([0, 1, 9_000_000_000_000_000_000], dtype="uint64"),
        }
    )

    table = from_pandas(df)
    values = table.values()

    assert all(isinstance(v, U8) for v in values[0])
    assert all(isinstance(v, I32) for v in values[1])
    assert all(isinstance(v, I64) for v in values[2])
    assert all(isinstance(v, I64) for v in values[3])

    # Values above each signed type's midpoint must not wrap negative.
    assert_column_values(table, "u8", [0, 200, 255])
    assert_column_values(table, "u16", [0, 40000, 65535])
    assert_column_values(table, "u32", [0, 3_000_000_000, 4_294_967_295])
    assert_column_values(table, "u64", [0, 1, 9_000_000_000_000_000_000])


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda pd: pd.DataFrame([[1, 2]], columns=["a", "a"]), "Duplicate column names: 'a'"),
        (lambda pd: pd.DataFrame({0: [1], 1: [2]}), r"must be str; got 0 \(int\) and 1 more"),
        (
            lambda pd: pd.DataFrame(
                [[1, 2]], columns=pd.MultiIndex.from_tuples([("a", "x"), ("a", "y")])
            ),
            "2-level MultiIndex",
        ),
        (lambda pd: pd.DataFrame({"m": ["x", 1, 2.5]}), "Column 'm'.*row 1 is int 1$"),
        (lambda pd: pd.DataFrame({"b": [b"x", b"y"]}), "Column 'b'.*bytes b'x'; decode it first"),
        (lambda pd: pd.DataFrame({"l": [[1, 2], [3]]}), "Column 'l'.*row 0 is list"),
    ],
)
def test_from_pandas_unconvertible_columns_name_the_problem(pandas, make, message):
    # These used to fail inside the conversion with AttributeError, "bad
    # argument type for built-in operation" or an ambiguous-truth ValueError.
    with pytest.raises(PDDataFrameConversionError, match=message):
        from_pandas(make(pandas))


def test_from_pandas_index_only_frame_says_reset_index(pandas):
    df = pandas.DataFrame({"a": [1, 2], "b": [3, 4]}).set_index(["a", "b"])
    with pytest.raises(ValueError, match=r"Cannot convert empty DataFrame.*reset_index"):
        from_pandas(df)


def test_from_pandas_object_column_with_nulls_still_converts(pandas):
    df = pandas.DataFrame({"s": ["x", None, "y"]})
    table = from_pandas(df)
    vec = table.at_column("s")
    assert [None if vec[i] is Null else vec[i].value for i in range(3)] == ["x", None, "y"]
