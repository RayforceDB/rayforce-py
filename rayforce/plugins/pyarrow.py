"""
PyArrow plugin.

Convert a ``pyarrow.Table`` into a Rayforce ``Table``, mirroring the
polars/pandas plugins. Numeric/boolean/string columns take a zero-copy
Arrow buffer fast path (see ``SUPPORTED_TYPES``); temporal and other types
fall back to ``to_pylist()``. The parquet plugin reuses this conversion.

``to_arrow()`` converts the other way, from a Rayforce ``Table`` to a
``pyarrow.Table``. pyarrow stays an optional dependency: it is only imported
when one of the conversion functions is called.
"""

from __future__ import annotations

import typing as t

import numpy as np

from rayforce import _rayforce_c as r
from rayforce.errors import RayforceConversionError
from rayforce.ffi import FFI
from rayforce.plugins import errors
from rayforce.types import (
    B8,
    F64,
    I16,
    I32,
    I64,
    U8,
    Date,
    String,
    Symbol,
    Table,
    Time,
    Timestamp,
    Vector,
)
from rayforce.types.null import Null

if t.TYPE_CHECKING:
    import pyarrow as pa  # type: ignore[import-not-found]

    from rayforce.types.base import RayObject

# Types eligible for the zero-copy Arrow buffer fast path. Temporal types are
# deliberately excluded: their buffer carries an Arrow unit/epoch the fast path
# does not rescale, so they go through to_pylist() (like the polars/pandas
# plugins) to preserve correct values.
SUPPORTED_TYPES = (
    r.TYPE_I16,
    r.TYPE_I32,
    r.TYPE_I64,
    r.TYPE_F64,
    r.TYPE_B8,
    r.TYPE_U8,
    r.TYPE_STR,
)

_TEMPORAL_TYPES = (Date, Time, Timestamp)


def _infer_ray_type_from_arrow_type(pa: t.Any, arrow_type: t.Any) -> type[RayObject]:
    if pa.types.is_boolean(arrow_type):
        return B8
    if pa.types.is_uint8(arrow_type):
        return U8
    if pa.types.is_int8(arrow_type) or pa.types.is_int16(arrow_type):
        # signed int8 widens to I16 (U8 is unsigned and would wrap negatives) — #M10
        return I16
    # Unsigned types widen to the next signed width: mapping them to the
    # same-width signed type would let the raw-buffer fast path memcpy the
    # payload verbatim, silently flipping values >= 2^(n-1) negative. The
    # widened target has a larger element size, so the fast path rejects the
    # buffer and conversion falls back to exact per-value copying.
    if pa.types.is_uint16(arrow_type):
        return I32
    if pa.types.is_int32(arrow_type):
        return I32
    if pa.types.is_uint32(arrow_type):
        return I64
    if pa.types.is_int64(arrow_type) or pa.types.is_uint64(arrow_type):
        return I64
    if pa.types.is_float32(arrow_type) or pa.types.is_float64(arrow_type):
        return F64
    if pa.types.is_string(arrow_type) or pa.types.is_large_string(arrow_type):
        return String
    if pa.types.is_timestamp(arrow_type) or pa.types.is_date64(arrow_type):
        return Timestamp
    if pa.types.is_date32(arrow_type):
        return Date
    if pa.types.is_time32(arrow_type):
        return Time
    return String


def _buffer_layout_matches(pa: t.Any, arrow_type: t.Any) -> bool:
    """Whether the Arrow data buffer has exactly the layout the C fast path
    copies. Widened types (int8, uint16, uint32, float32) and 64-bit-offset
    strings do not: copying their bytes verbatim reinterprets the values."""
    is_ = pa.types
    return (
        is_.is_int16(arrow_type)
        or is_.is_int32(arrow_type)
        or is_.is_int64(arrow_type)
        or is_.is_float64(arrow_type)
        or is_.is_uint8(arrow_type)
        or is_.is_boolean(arrow_type)
        or is_.is_string(arrow_type)
        or is_.is_binary(arrow_type)
    )


def _vector_from_arrow_buffer(pa: t.Any, arr: t.Any, ray_type: type[RayObject]) -> Vector:
    type_code = abs(ray_type.type_code)
    if type_code not in SUPPORTED_TYPES:
        raise errors.ParquetConversionError(f"Type code {type_code} is not supported")
    if pa.types.is_large_string(arr.type) or pa.types.is_large_binary(arr.type):
        # 64-bit offsets; the fast path reads 32-bit ones. A column too big
        # for 32-bit offsets fails the cast and takes the per-value fallback.
        narrow = pa.string() if pa.types.is_large_string(arr.type) else pa.binary()
        arr = arr.cast(narrow)
    if not _buffer_layout_matches(pa, arr.type):
        raise errors.ParquetConversionError(f"No raw-buffer fast path for {arr.type}")
    if arr.offset:
        # A sliced array shares its parent's buffers; the fast path reads them
        # from the start, so compact the slice first.
        arr = pa.concat_arrays([arr])

    vector_ptr = FFI.init_vector_from_arrow_array(type_code=type_code, arrow_array=arr)
    return Vector(ptr=vector_ptr, ray_type=ray_type)


def _text(column: str, value: t.Any) -> str:
    """A string-like value on the per-value path. ``binary`` and
    ``large_binary`` give ``bytes``: decode them, so the column holds the text
    the fast path would, never ``str(b"...")``. Bytes that are not UTF-8 have
    no ``String`` here, so the import fails instead of storing something else."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            return bytes(value).decode("utf-8")
        except UnicodeDecodeError as e:
            raise errors.ParquetConversionError(
                f"Column {column!r}: a binary value is not UTF-8 ({e.reason} at byte {e.start}), "
                "so it cannot become a String"
            ) from None
    return str(value)


def _table_from_arrow(pa: t.Any, table: t.Any, *, strings_as_symbols: bool = False) -> Table:
    """Convert a ``pyarrow.Table`` to a Rayforce ``Table``. Handles zero-row
    tables (used by ``load_parquet`` for schema-only files). When
    ``strings_as_symbols`` is set, string columns become ``Symbol`` instead of
    ``String`` (matching the polars/pandas plugins)."""
    vectors: dict[str, Vector] = {}
    for field in table.schema:
        ray_type = _infer_ray_type_from_arrow_type(pa, field.type)
        col = table[field.name]
        arr = col.combine_chunks() if col.num_chunks > 1 else col.chunk(0)

        if ray_type is String and strings_as_symbols:
            vectors[field.name] = Vector(items=arr.to_pylist(), ray_type=Symbol)
            del arr
            continue

        if ray_type in _TEMPORAL_TYPES:
            vectors[field.name] = Vector(items=arr.to_pylist(), ray_type=ray_type)
            del arr
            continue

        if pa.types.is_uint64(field.type):
            # uint64 shares I64's byte width, so the raw-buffer fast path
            # would reinterpret values >= 2^63 as negative. Convert via
            # Python ints instead; out-of-range values then raise loudly.
            vectors[field.name] = Vector(items=arr.to_pylist(), ray_type=I64)
            del arr
            continue

        try:
            vectors[field.name] = _vector_from_arrow_buffer(pa, arr, ray_type)
        except Exception:
            values = arr.to_pylist()
            if ray_type == String:
                vectors[field.name] = Vector(
                    items=[None if v is None else String(_text(field.name, v)) for v in values],
                    ray_type=String,
                )
            else:
                vectors[field.name] = Vector(items=values, ray_type=ray_type)
        del arr

    return Table(vectors)


def from_arrow(table: pa.Table, *, strings_as_symbols: bool = False) -> Table:
    try:
        import pyarrow as pa  # type: ignore[import-not-found]
    except ImportError as e:
        raise ImportError(
            "pyarrow is required for from_arrow(). Install it with: pip install rayforce-py[parquet]"
        ) from e

    if not isinstance(table, pa.Table):
        raise TypeError(f"Expected pyarrow.Table, got {type(table)}")

    if table.num_rows == 0:
        raise ValueError("Cannot convert empty Table")

    return _table_from_arrow(pa, table, strings_as_symbols=strings_as_symbols)


# --- Rayforce -> Arrow ------------------------------------------------------

# Rayforce temporal epoch is 2000-01-01 (UTC); Arrow's is 1970-01-01.
_EPOCH_OFFSET_DAYS = 10_957
_EPOCH_OFFSET_NS = _EPOCH_OFFSET_DAYS * 86_400 * 1_000_000_000
_NS_PER_UNIT = {"s": 1_000_000_000, "ms": 1_000_000, "us": 1_000, "ns": 1}
_MS_PER_DAY = 86_400_000
_I32_MIN, _I32_MAX = -(2**31), 2**31 - 1
_I64_MAX = 2**63 - 1

# Fixed-width Rayforce vector types: (numpy dtype of the raw buffer, Arrow type
# factory). Widths are kept as-is (I16 -> int16, F32 -> float32, ...).
_NUMERIC_TO_ARROW: dict[int, tuple[str, str]] = {
    r.TYPE_B8: ("bool", "bool_"),
    r.TYPE_U8: ("uint8", "uint8"),
    r.TYPE_I16: ("int16", "int16"),
    r.TYPE_I32: ("int32", "int32"),
    r.TYPE_I64: ("int64", "int64"),
    r.TYPE_F32: ("float32", "float32"),
    r.TYPE_F64: ("float64", "float64"),
}


def _column_name(col: t.Any) -> str:
    return col.value if hasattr(col, "value") else str(col)


def _raw_values(vec: t.Any, dtype: str) -> t.Any:
    return np.frombuffer(FFI.read_vector_raw(vec.ptr), dtype=dtype)


def _null_mask(vec: t.Any) -> t.Any:
    """The validity of every element, as the vector reports it: the engine
    reads the minimum of a signed integer type and ``NaN`` as null, so those
    become Arrow nulls like any other null. Returns ``None`` when there are no
    nulls."""
    n = len(vec)
    mask = np.fromiter((FFI.vec_is_null(vec.ptr, i) for i in range(n)), dtype=bool, count=n)
    return mask if mask.any() else None


def _check_fits(name: str, values: t.Any, mask: t.Any, *, lo: int, hi: int, what: str) -> None:
    valid = values if mask is None else values[~mask]
    if valid.size and (int(valid.min()) < lo or int(valid.max()) > hi):
        raise RayforceConversionError(f"Column {name!r}: {what} is out of range for the Arrow type")


def _arrow_array_from_vector(pa: t.Any, name: str, vec: t.Any, *, timestamp_unit: str) -> t.Any:
    type_code = FFI.get_obj_type(vec.ptr) if isinstance(vec, Vector) else None

    if type_code in _NUMERIC_TO_ARROW:
        dtype, arrow_factory = _NUMERIC_TO_ARROW[type_code]
        mask = _null_mask(vec)
        return pa.array(_raw_values(vec, dtype), type=getattr(pa, arrow_factory)(), mask=mask)

    if type_code in (r.TYPE_STR, r.TYPE_SYMBOL):
        # Both map to plain utf8: Arrow has no interned-symbol type, so
        # Symbol vs String is not preserved (see from_arrow strings_as_symbols).
        items = [None if v is Null else v.value for v in vec]
        return pa.array(items, type=pa.string())

    if type_code == r.TYPE_DATE:
        mask = _null_mask(vec)
        days = _raw_values(vec, "int32").astype(np.int64) + _EPOCH_OFFSET_DAYS
        if mask is not None:
            days[mask] = 0
        _check_fits(name, days, mask, lo=_I32_MIN, hi=_I32_MAX, what="date")
        return pa.array(days.astype(np.int32), type=pa.int32(), mask=mask).cast(pa.date32())

    if type_code == r.TYPE_TIME:
        mask = _null_mask(vec)
        millis = _raw_values(vec, "int32")
        if mask is not None:
            millis = millis.copy()
            millis[mask] = 0
        # time32 is a time of day; Rayforce Time values outside one day
        # (e.g. results of arithmetic) have no Arrow time32 representation.
        _check_fits(name, millis, mask, lo=0, hi=_MS_PER_DAY - 1, what="time of day")
        return pa.array(millis, type=pa.int32(), mask=mask).cast(pa.time32("ms"))

    if type_code == r.TYPE_TIMESTAMP:
        mask = _null_mask(vec)
        ns = _raw_values(vec, "int64").copy()
        if mask is not None:
            ns[mask] = 0
        factor = _NS_PER_UNIT[timestamp_unit]
        if factor > 1:
            if (ns % factor).any():
                raise RayforceConversionError(
                    f"Column {name!r}: timestamps have sub-{timestamp_unit} precision; "
                    f"converting to unit {timestamp_unit!r} would truncate them. "
                    "Use a finer timestamp_unit."
                )
            values = ns // factor + _EPOCH_OFFSET_NS // factor
        else:
            _check_fits(
                name, ns, mask, lo=-(2**63), hi=_I64_MAX - _EPOCH_OFFSET_NS, what="timestamp"
            )
            values = ns + _EPOCH_OFFSET_NS
        return pa.array(values, type=pa.int64(), mask=mask).cast(
            pa.timestamp(timestamp_unit, tz="UTC")
        )

    kind = type(vec).__name__ if type_code is None else f"type code {type_code}"
    raise RayforceConversionError(f"Column {name!r}: {kind} has no supported Arrow representation")


def to_arrow(table: Table, *, timestamp_unit: str = "ns") -> pa.Table:
    """Convert a Rayforce ``Table`` into a ``pyarrow.Table``.

    Column order and integer/float widths are preserved and Rayforce nulls
    become Arrow nulls. ``String`` and ``Symbol`` columns both become
    ``string``; ``Date`` -> ``date32``; ``Time`` -> ``time32[ms]``;
    ``Timestamp`` -> ``timestamp[timestamp_unit, tz=UTC]``. Columns that cannot
    be represented exactly (GUID, generic lists, timestamps that do not fit
    or would be truncated by ``timestamp_unit``, times outside one day) raise
    ``RayforceConversionError`` instead of being converted lossily.
    """
    try:
        import pyarrow as pa  # type: ignore[import-not-found]
    except ImportError as e:
        raise ImportError(
            "pyarrow is required for to_arrow(). Install it with: pip install rayforce-py[parquet]"
        ) from e

    if not isinstance(table, Table):
        raise TypeError(f"Expected rayforce Table, got {type(table)}")
    if timestamp_unit not in _NS_PER_UNIT:
        raise ValueError(
            f"timestamp_unit must be one of {sorted(_NS_PER_UNIT)}, got {timestamp_unit!r}"
        )

    names = [_column_name(c) for c in table.columns()]
    arrays = [
        _arrow_array_from_vector(pa, name, vec, timestamp_unit=timestamp_unit)
        for name, vec in zip(names, table.values(), strict=True)
    ]
    return pa.Table.from_arrays(arrays, names=names)
