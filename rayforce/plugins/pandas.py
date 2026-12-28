from __future__ import annotations

import datetime as dt
import typing as t

from rayforce.plugins import errors
from rayforce.types import B8, F64, I16, I32, I64, U8, Date, Symbol, Table, Timestamp, Vector

if t.TYPE_CHECKING:
    import pandas as pd  # type: ignore[import-untyped]

    from rayforce.types.base import RayObject


_PANDAS_DTYPE_TO_RAY: dict[str, type[RayObject]] = {
    "bool": B8,
    "boolean": B8,
    "bool_": B8,
    "bool8": B8,
    "int8": I16,
    "int16": I16,
    "int32": I32,
    "int": I32,
    "int64": I64,
    "int_": I64,
    "long": I64,
    # Unsigned ints widen to the next signed width so values never wrap
    # (mirrors the pyarrow plugin); uint64 has no lossless target and maps to
    # I64 (values >= 2**63 overflow, same as pyarrow).
    "uint8": U8,
    "uint16": I32,
    "uint32": I64,
    "uint64": I64,
    "float32": F64,
    "float": F64,
    "float_": F64,
    "float64": F64,
    "double": F64,
    "object": Symbol,
    "string": Symbol,
    "str": Symbol,
    "str[pyarrow]": Symbol,
    "str[python]": Symbol,
    "datetime64[ns]": Timestamp,
    "datetime64": Timestamp,
    "datetime": Timestamp,
    "timestamp": Timestamp,
    "date": Date,
}

# numpy dtype.kind → ray type, used when string lookup fails.
_PANDAS_DTYPE_KIND_TO_RAY: dict[str, type[RayObject]] = {
    "b": B8,
    "i": I64,
    "u": I64,
    "f": F64,
    "O": Symbol,
    "M": Timestamp,
}


def _infer_ray_type_from_pandas_dtype(dtype: t.Any) -> type[RayObject]:
    ray_type = _PANDAS_DTYPE_TO_RAY.get(str(dtype).lower())
    if ray_type is not None:
        return ray_type
    kind = getattr(dtype, "kind", None)
    if kind is not None:
        ray_type = _PANDAS_DTYPE_KIND_TO_RAY.get(kind)
        if ray_type is not None:
            return ray_type
    return Symbol


def _check_columns(pd: t.Any, df: t.Any) -> None:
    """Refuse column labels a Table cannot hold, naming them, before any column
    is converted. ``df[name]`` on a duplicate label is a frame, and a label
    that is not ``str`` is not a column name, so both used to fail deep inside
    the conversion with an unrelated error."""
    if isinstance(df.columns, pd.MultiIndex):
        raise errors.PDDataFrameConversionError(
            f"Column labels are a {df.columns.nlevels}-level MultiIndex; a Table needs one "
            "str name per column (join the levels, e.g. "
            "df.columns = ['_'.join(map(str, c)) for c in df.columns])"
        )
    bad = [c for c in df.columns if not isinstance(c, str)]
    if bad:
        raise errors.PDDataFrameConversionError(
            f"Column names must be str; got {bad[0]!r} ({type(bad[0]).__name__})"
            + (f" and {len(bad) - 1} more" if len(bad) > 1 else "")
            + " (e.g. df.columns = df.columns.astype(str))"
        )
    dups = sorted({c for c in df.columns if (df.columns == c).sum() > 1})
    if dups:
        raise errors.PDDataFrameConversionError(
            f"Duplicate column names: {', '.join(map(repr, dups))}"
        )


def _check_symbol_values(name: str, values: list[t.Any]) -> None:
    """An object column that becomes a Symbol vector must hold only str (or
    nulls, already None here). Name the column and the first other value
    instead of failing with "bad argument type for built-in operation"."""
    for i, v in enumerate(values):
        if v is None or isinstance(v, str):
            continue
        hint = "; decode it first (e.g. .str.decode('utf-8'))" if isinstance(v, bytes) else ""
        raise errors.PDDataFrameConversionError(
            f"Column {name!r}: an object column must hold only str values (or nulls) to become "
            f"Symbol; row {i} is {type(v).__name__} {v!r:.40}{hint}"
        )


def from_pandas(df: pd.DataFrame) -> Table:
    try:
        import pandas as pd  # type: ignore[import-untyped]
    except ImportError as e:
        raise ImportError(
            "pandas is required for from_pandas(). Install it with: pip install rayforce-py[pandas]"
        ) from e

    if not isinstance(df, pd.DataFrame):
        raise TypeError(f"Expected pandas.DataFrame, got {type(df)}")

    if df.empty:
        hint = ""
        if len(df.columns) == 0 and not isinstance(df.index, pd.RangeIndex):
            hint = (
                " (it has no columns; the index is not converted, so call df.reset_index() first)"
            )
        raise ValueError(f"Cannot convert empty DataFrame{hint}")

    _check_columns(pd, df)

    vectors: dict[str, Vector] = {}
    for col_name in df.columns:
        col_series = df[col_name]
        dtype = col_series.dtype

        ray_type = _infer_ray_type_from_pandas_dtype(dtype)
        if dtype == "object" or str(dtype).lower() == "object":
            first_val = col_series.dropna().iloc[0] if not col_series.dropna().empty else None
            if first_val is not None:
                if isinstance(first_val, bool):
                    ray_type = B8
                elif isinstance(first_val, dt.date):
                    ray_type = Date
                elif isinstance(first_val, dt.datetime):
                    ray_type = Timestamp

        # Convert pandas Timestamp objects to datetime.datetime before passing to C API
        def convert_value(val):
            # pd.isna on a list or array answers per element; only a scalar
            # can be a null here
            if pd.api.types.is_scalar(val) and pd.isna(val):
                return None
            # Convert pandas Timestamp to datetime.datetime
            if hasattr(val, "to_pydatetime"):
                return val.to_pydatetime()
            return val

        items = [convert_value(val) for val in col_series.tolist()]
        if ray_type is Symbol:
            _check_symbol_values(col_name, items)
        vectors[col_name] = Vector(items=items, ray_type=ray_type)

    return Table(vectors)
