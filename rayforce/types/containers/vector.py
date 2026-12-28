from __future__ import annotations

from fractions import Fraction
import struct
import typing as t
import uuid

import numpy as np

from rayforce import _rayforce_c as r
from rayforce import errors, utils
from rayforce.ffi import FFI
from rayforce.types.base import (
    AggContainerMixin,
    AriphmeticContainerMixin,
    ComparisonContainerMixin,
    ElementAccessContainerMixin,
    FunctionalContainerMixin,
    IterableContainerMixin,
    RayObject,
    SearchContainerMixin,
    SetOperationContainerMixin,
    SortContainerMixin,
)
from rayforce.types.scalars.other.symbol import Symbol

_RAW_FORMATS: dict[int, tuple[str, int]] = {
    r.TYPE_U8: ("B", 1),
    r.TYPE_B8: ("b", 1),
    r.TYPE_I16: ("h", 2),
    r.TYPE_I32: ("i", 4),
    r.TYPE_I64: ("q", 8),
    r.TYPE_F32: ("f", 4),
    r.TYPE_F64: ("d", 8),
    r.TYPE_DATE: ("i", 4),
    r.TYPE_TIME: ("i", 4),
    r.TYPE_TIMESTAMP: ("q", 8),
    r.TYPE_TIMESPAN: ("q", 8),
}
_NUMPY_TO_RAY: dict[str, int] = {
    "uint8": r.TYPE_U8,
    "bool": r.TYPE_B8,
    "int16": r.TYPE_I16,
    "int32": r.TYPE_I32,
    "int64": r.TYPE_I64,
    "float32": r.TYPE_F32,
    "float64": r.TYPE_F64,
}
_RAY_TO_NUMPY: dict[int, str] = {
    r.TYPE_U8: "uint8",
    r.TYPE_B8: "bool",
    r.TYPE_I16: "int16",
    r.TYPE_I32: "int32",
    r.TYPE_I64: "int64",
    r.TYPE_F32: "float32",
    r.TYPE_F64: "float64",
    r.TYPE_DATE: "int32",
    r.TYPE_TIME: "int32",
    r.TYPE_TIMESTAMP: "int64",
}
# Auto-widen numpy dtypes that have no direct rayforce equivalent
_NUMPY_WIDEN: dict[str, str] = {
    "float16": "float32",
    "int8": "int16",
    "uint16": "int32",
    "uint32": "int64",
}
# Epoch offset: rayforce uses 2000-01-01, numpy uses 1970-01-01
_EPOCH_OFFSET_DAYS = 10_957  # (2000-01-01 - 1970-01-01).days
_EPOCH_OFFSET_NS = _EPOCH_OFFSET_DAYS * 86_400 * 1_000_000_000
_I32_NULL = np.int32(np.iinfo(np.int32).min)  # -2147483648
_I64_NULL = np.int64(np.iinfo(np.int64).min)  # iNaT

_NUMPY_DTYPES: dict[int, t.Any] = {
    r.TYPE_U8: np.uint8,
    r.TYPE_B8: np.bool_,
    r.TYPE_I16: np.int16,
    r.TYPE_I32: np.int32,
    r.TYPE_I64: np.int64,
    r.TYPE_F32: np.float32,
    r.TYPE_F64: np.float64,
    r.TYPE_DATE: np.int32,
    r.TYPE_TIME: np.int32,
    r.TYPE_TIMESTAMP: np.int64,
    r.TYPE_TIMESPAN: np.int64,
}


def _cast_temporal(arr: t.Any, dtype: str) -> t.Any:
    overflow = errors.RayforceInitError(f"numpy array holds values that overflow {dtype}")
    try:
        out = arr.astype(dtype)
    except OverflowError as e:
        raise overflow from e
    if out.dtype != arr.dtype and np.can_cast(arr.dtype, out.dtype, "safe"):
        # A cast to a finer unit is lossless, so it must round-trip. numpy
        # before 2.5 wraps silently when it overflows, and no version checks
        # years and months; casting back to the coarser unit cannot overflow,
        # so a wrapped value shows up as a mismatch.
        valid = ~np.isnat(arr)
        if (out.astype(arr.dtype)[valid] != arr[valid]).any():
            raise overflow
    return out


def _check_range(values: t.Any, valid: t.Any, lo: int, hi: int, what: str) -> None:
    if ((values[valid] < lo) | (values[valid] > hi)).any():
        raise errors.RayforceInitError(f"numpy array holds values outside the {what} range")


# Nanoseconds per timedelta64 unit, for exact conversion to Timespan. "Y" and
# "M" are missing on purpose: they have no fixed length in nanoseconds.
# Generic (unitless) timedelta64 is taken as nanoseconds, as numpy's own cast
# to timedelta64[ns] does.
_TIMEDELTA_NS_PER_UNIT: dict[str, Fraction] = {
    "W": Fraction(7 * 86_400 * 10**9),
    "D": Fraction(86_400 * 10**9),
    "h": Fraction(3_600 * 10**9),
    "m": Fraction(60 * 10**9),
    "s": Fraction(10**9),
    "ms": Fraction(10**6),
    "us": Fraction(10**3),
    "ns": Fraction(1),
    "ps": Fraction(1, 10**3),
    "fs": Fraction(1, 10**6),
    "as": Fraction(1, 10**9),
    "generic": Fraction(1),
}
_I64_MAX = int(np.iinfo(np.int64).max)


def _timedelta64_to_timespan_ns(arr: t.Any) -> tuple[t.Any, t.Any]:
    """Convert a 1-D timedelta64 array to int64 nanoseconds for a Timespan.

    Returns ``(ns, nat_mask)``. NaT stays int64 min, the Timespan null sentinel.
    Values below a nanosecond round toward negative infinity (floor), as numpy's
    ``astype("timedelta64[ns]")`` does. A value outside the Timespan range
    (+/-(2**63 - 1) ns, about +/-106751 days) raises ``OverflowError``: the range
    is checked before scaling because numpy < 2.5 silently wraps the cast, and
    can even wrap a valid duration onto the NaT/null sentinel.
    """
    unit, count = np.datetime_data(arr.dtype)
    per_unit = _TIMEDELTA_NS_PER_UNIT.get(unit)
    if per_unit is None:
        raise errors.RayforceInitError(
            f"Cannot convert timedelta64[{unit}] to Timespan: the unit has no fixed "
            "length in nanoseconds"
        )
    factor = per_unit * count
    num, den = factor.numerator, factor.denominator

    # view(np.int64) reinterprets the bytes as native int64, so an array in the
    # opposite byte order (e.g. ">m8[ns]" on little-endian) must be swapped to
    # native first. Unit and multiplier are kept; contiguity alone does not do this.
    if not arr.dtype.isnative:
        arr = arr.astype(arr.dtype.newbyteorder("="))
    raw = arr.view(np.int64)
    nat_mask = raw == _I64_NULL
    values = np.where(nat_mask, np.int64(0), raw)

    # The result floor(v * num / den) must lie in [-(2**63 - 1), 2**63 - 1]
    # (int64 min is the null sentinel). Solved for v with exact Python ints,
    # hi is the largest and lo the smallest raw value that stays in range.
    hi = -((-(_I64_MAX + 1) * den) // num) - 1
    lo = -((_I64_MAX * den) // num)
    bad = np.zeros(len(values), dtype=bool)
    if hi < _I64_MAX:
        bad |= values > hi
    if lo > -_I64_MAX:
        bad |= values < lo
    if bad.any():
        idx = int(np.flatnonzero(bad)[0])
        raise OverflowError(
            f"timedelta64 value {arr[idx]!r} at index {idx} is out of range for a "
            "Timespan (int64 nanoseconds, about +/-106751 days)"
        )

    if num > _I64_MAX:
        # Only zero passes the range check when one unit exceeds int64 ns.
        ns = np.zeros(len(values), dtype=np.int64)
    elif den == 1:
        ns = values * np.int64(num)  # in range, checked above
    else:
        # floor(v * num / den) without forming v * num: split v = q * den + rem
        # with 0 <= rem < den (floor divmod). rem * num < den * num stays well
        # inside int64 for every unit numpy supports. q * num may wrap for a
        # result at the very bottom of the range, but the wrapped sum is still
        # exact modulo 2**64 and the final value is in range.
        q, rem = np.divmod(values, np.int64(den))
        with np.errstate(over="ignore"):
            ns = q * np.int64(num) + (rem * np.int64(num)) // np.int64(den)
    ns = np.ascontiguousarray(ns, dtype=np.int64)
    ns[nat_mask] = _I64_NULL
    return ns, nat_mask


def _apply_null_mask(vec: Vector, mask: t.Any) -> None:
    if not mask.any():
        return
    for idx in np.flatnonzero(mask).tolist():
        FFI.vec_set_null(vec.ptr, int(idx), is_null=True)


class Vector(
    SortContainerMixin,
    IterableContainerMixin,
    AggContainerMixin,
    AriphmeticContainerMixin,
    ComparisonContainerMixin,
    ElementAccessContainerMixin,
    SetOperationContainerMixin,
    SearchContainerMixin,
    FunctionalContainerMixin,
):
    def __init__(
        self,
        items: t.Sequence[t.Any] | None = None,
        *,
        ptr: r.RayObject | None = None,
        ray_type: type[RayObject] | int | None = None,
        length: int | None = None,
    ):
        if ptr is not None:
            self.ptr = ptr
            self._validate_ptr(ptr)

        elif items is not None:
            if ray_type is None:
                if not items:
                    raise errors.RayforceInitError("Cannot infer vector type for empty items")
                ray_type = FFI.get_obj_type(utils.python_to_ray(items[0]))
            self.ptr = self._create_from_value(value=items, ray_type=ray_type)

        elif length is not None and ray_type is not None:
            # Allocates and zero-fills all `length` elements now (8 or 16 bytes
            # each); the C side refuses more than physical memory (MemoryError).
            type_code = abs(ray_type if isinstance(ray_type, int) else ray_type.type_code)
            self.ptr = FFI.init_vector(type_code, length)

        else:
            raise errors.RayforceInitError(
                "Vector requires either items, ptr, or (ray_type + length)",
            )

    def _create_from_value(  # type: ignore[override]
        self, value: t.Sequence[t.Any], ray_type: type[RayObject] | int
    ) -> r.RayObject:
        type_code = abs(ray_type if isinstance(ray_type, int) else ray_type.type_code)
        return FFI.init_vector(type_code, list(value))

    def to_python(self) -> list:
        return list(self)

    def __len__(self) -> int:
        return FFI.get_obj_length(self.ptr)

    def __getitem__(self, idx: int) -> t.Any:
        if idx < 0:
            idx = len(self) + idx
        if idx < 0 or idx >= len(self):
            raise errors.RayforceIndexError(f"Vector index out of range: {idx}")

        vec_type = FFI.get_obj_type(self.ptr)

        # TYPE_TIMESPAN (16) sits above TYPE_STR, so name it explicitly; without
        # this a null element would box as a sentinel duration of ~-106751 days.
        if (0 < vec_type <= r.TYPE_STR or vec_type == r.TYPE_TIMESPAN) and FFI.vec_is_null(
            self.ptr, idx
        ):
            from rayforce.types.null import Null

            return Null

        # v2 has no RAY_F32 scalar atom, so collection_elem can't box F32 vec
        # elements. Read the raw bytes and box as F32 (length-1 vector under
        # the hood — see scalars/numeric/float32.py).
        if vec_type == r.TYPE_F32:
            from rayforce.types.scalars.numeric.float32 import F32

            raw = FFI.read_vector_raw(self.ptr)
            return F32(struct.unpack_from("<f", raw, idx * 4)[0])

        return utils.ray_to_python(FFI.at_idx(self.ptr, idx))

    def __setitem__(self, idx: int, value: t.Any) -> None:
        if idx < 0:
            idx = len(self) + idx
        if not 0 <= idx < len(self):
            raise errors.RayforceIndexError(f"Vector index out of range: {idx}")

        # Coerce plain Python values to the vector's element type so that
        # insert_obj receives a scalar whose type matches the vector.
        # Without this, e.g. inserting an int (I64) into an I16 vector
        # corrupts the vector type at the C level.
        from rayforce.types.null import Null
        from rayforce.types.registry import TypeRegistry

        vec_type = FFI.get_obj_type(self.ptr)
        scalar_class = TypeRegistry.get(-vec_type)
        if (
            scalar_class is not None
            and scalar_class is not Null
            and not isinstance(value, RayObject)
        ):
            ptr = scalar_class(value).ptr  # type: ignore[call-arg]
        else:
            ptr = utils.python_to_ray(value)

        FFI.set_obj(obj=self.ptr, idx=FFI.init_i64(idx), value=ptr)

    def __iter__(self) -> t.Iterator[t.Any]:
        for i in range(len(self)):
            yield self[i]

    def to_list(self) -> list:
        fmt_info = _RAW_FORMATS.get(FFI.get_obj_type(self.ptr))
        if fmt_info is None:
            from rayforce.types.null import Null

            return [el if el is Null else el.value for el in self]  # Fallback
        fmt_char, _ = fmt_info
        values = list(struct.unpack(f"<{len(self)}{fmt_char}", FFI.read_vector_raw(self.ptr)))
        # The raw buffer carries each null's sentinel; surface it as Null to match
        # __getitem__/to_python instead of leaking the sentinel integer (see #M3).
        null_mask = self._null_mask()
        if null_mask.any():
            from rayforce.types.null import Null

            values = [Null if is_null else v for is_null, v in zip(null_mask, values, strict=True)]
        return values

    def _null_mask(self) -> t.Any:
        n = len(self)
        if n == 0:
            return np.zeros(0, dtype=bool)
        if (dtype := _NUMPY_DTYPES.get(FFI.get_obj_type(self.ptr))) is not None:
            # Nulls are in-band sentinels gated by a vec-level flag, so compare
            # the payload in bulk and probe the flag once through one element.
            raw = np.frombuffer(FFI.read_vector_raw(self.ptr), dtype=dtype)
            if raw.dtype.kind == "f":
                mask = np.isnan(raw)
            elif raw.dtype.kind == "i":
                mask = raw == np.iinfo(raw.dtype).min
            else:
                return np.zeros(n, dtype=bool)
            if mask.any() and not FFI.vec_is_null(self.ptr, int(mask.argmax())):
                mask = np.zeros(n, dtype=bool)
            return mask
        return np.fromiter(
            (FFI.vec_is_null(self.ptr, i) for i in range(n)),
            dtype=bool,
            count=n,
        )

    def to_numpy(self) -> t.Any:
        type_code = FFI.get_obj_type(self.ptr)
        dtype = _NUMPY_DTYPES.get(type_code)
        if dtype is None:
            from rayforce.types.null import Null

            # A null symbol/string is the empty one; a null GUID has no value.
            fill = None if type_code == r.TYPE_GUID else ""
            items = [fill if x is Null else x for x in self.to_list()]
            return np.array(items, dtype=object if type_code == r.TYPE_GUID else None)
        raw = np.frombuffer(FFI.read_vector_raw(self.ptr), dtype=dtype)
        if type_code == r.TYPE_TIMESTAMP:
            null_mask = self._null_mask()
            if null_mask.any():
                adjusted = raw.copy()
                adjusted[null_mask] = 0
                result = (adjusted + _EPOCH_OFFSET_NS).view("datetime64[ns]").copy()
                result[null_mask] = np.datetime64("NaT", "ns")
                return result
            return (raw + _EPOCH_OFFSET_NS).view("datetime64[ns]")
        if type_code == r.TYPE_DATE:
            null_mask = self._null_mask()
            if null_mask.any():
                safe = raw.astype(np.int64)
                safe[null_mask] = 0
                result = (safe + _EPOCH_OFFSET_DAYS).astype("datetime64[D]")
                result[null_mask] = np.datetime64("NaT", "D")
                return result
            return (raw.astype(np.int64) + _EPOCH_OFFSET_DAYS).astype("datetime64[D]")
        if type_code == r.TYPE_TIME:
            null_mask = self._null_mask()
            if null_mask.any():
                result = raw.astype("timedelta64[ms]").copy()
                result[null_mask] = np.timedelta64("NaT", "ms")
                return result
            return raw.astype("timedelta64[ms]")
        if type_code == r.TYPE_TIMESPAN:
            result = raw.view("timedelta64[ns]")
            null_mask = self._null_mask()
            if null_mask.any():
                result = result.copy()
                result[null_mask] = np.timedelta64("NaT", "ns")
            return result
        return raw

    @classmethod
    def from_numpy(cls, arr: t.Any, *, ray_type: type[RayObject] | int | None = None) -> Vector:
        if not isinstance(arr, np.ndarray):
            raise errors.RayforceInitError("from_numpy requires a numpy ndarray")

        if arr.ndim != 1:
            raise errors.RayforceInitError(
                f"from_numpy requires a 1-D array, got {arr.ndim}-D array with shape {arr.shape}"
            )

        if isinstance(arr, np.ma.MaskedArray) and np.ma.is_masked(arr):
            raise errors.RayforceInitError(
                "from_numpy does not support masked values; call .filled() or .compressed() first"
            )

        if not arr.dtype.isnative:
            # The raw buffer is copied as-is, so it has to be in machine byte order.
            arr = arr.astype(arr.dtype.newbyteorder("="))
        arr = np.ascontiguousarray(arr)

        type_code = None
        if ray_type is not None:
            if isinstance(ray_type, bool) or not (
                isinstance(ray_type, int) or isinstance(getattr(ray_type, "type_code", None), int)
            ):
                raise errors.RayforceInitError(f"Invalid ray_type: {ray_type!r}")
            type_code = abs(ray_type if isinstance(ray_type, int) else ray_type.type_code)

        if arr.dtype.kind == "M" and type_code is not None:
            # Honour Date/Timestamp by converting the unit; the code below then
            # picks the type from the resolution.
            unit = {r.TYPE_DATE: "D", r.TYPE_TIMESTAMP: "ns"}.get(type_code)
            if unit is None:
                raise errors.RayforceInitError(
                    f"datetime64 array converts to Date or Timestamp, not ray_type {ray_type!r}"
                )
            arr = _cast_temporal(arr, f"datetime64[{unit}]")
        if arr.dtype.kind == "m" and type_code not in (None, r.TYPE_TIME, r.TYPE_TIMESPAN):
            raise errors.RayforceInitError(
                f"timedelta64 array converts to Time or Timespan, not ray_type {ray_type!r}"
            )

        if type_code is not None and arr.dtype.kind not in ("M", "m"):
            target_dtype = _RAY_TO_NUMPY.get(type_code)
            if target_dtype is None:
                if type_code not in (r.TYPE_SYMBOL, r.TYPE_STR, r.TYPE_GUID):
                    raise errors.RayforceInitError(
                        f"from_numpy cannot build a vector of ray_type {ray_type!r}"
                    )
                try:
                    items = arr.tolist()
                    if arr.dtype.kind == "S":
                        items = [x.decode() for x in items]
                    return cls(items=items, ray_type=type_code)
                except (TypeError, ValueError, RuntimeError) as e:
                    raise errors.RayforceInitError(
                        f"Cannot convert numpy dtype '{arr.dtype.name}' to ray_type {ray_type!r}: {e}"
                    ) from e
            if arr.dtype.name != target_dtype:
                # Never reinterpret raw bytes of another dtype (object arrays hold
                # pointers): convert the values, or refuse.
                if arr.dtype.kind in "iuf" and np.dtype(target_dtype).kind in "iu":
                    # astype wraps out-of-range values and turns NaN into a
                    # platform-dependent integer.
                    info = np.iinfo(target_dtype)
                    if not ((arr >= info.min) & (arr < info.max + 1)).all():
                        raise errors.RayforceInitError(
                            f"numpy array holds values (or NaN) outside the range of "
                            f"ray_type {ray_type!r}"
                        )
                try:
                    arr = np.ascontiguousarray(arr.astype(target_dtype))
                except (TypeError, ValueError, OverflowError) as e:
                    raise errors.RayforceInitError(
                        f"Cannot convert numpy dtype '{arr.dtype.name}' to ray_type {ray_type!r}: {e}"
                    ) from e
            return cls(ptr=FFI.init_vector_from_raw_buffer(type_code, len(arr), arr.data))

        if (maybe_code := _NUMPY_TO_RAY.get(arr.dtype.name)) is not None:
            return cls(ptr=FFI.init_vector_from_raw_buffer(maybe_code, len(arr), arr.data))

        # Auto-widen common dtypes (float32 → float64, int8 → int16)
        if (widen_to := _NUMPY_WIDEN.get(arr.dtype.name)) is not None:
            arr = arr.astype(widen_to)
            code = _NUMPY_TO_RAY[widen_to]
            return cls(ptr=FFI.init_vector_from_raw_buffer(code, len(arr), arr.data))

        # datetime64 -> Timestamp or Date
        if arr.dtype.kind == "M":
            resolution = np.datetime_data(arr.dtype)[0]
            if resolution == "D":
                raw_i64 = arr.view(np.int64)
                nat_mask = raw_i64 == _I64_NULL
                # int32 min is the null sentinel, so the valid range starts above it
                _check_range(
                    raw_i64,
                    ~nat_mask,
                    int(_I32_NULL) + 1 + _EPOCH_OFFSET_DAYS,
                    np.iinfo(np.int32).max + _EPOCH_OFFSET_DAYS,
                    "Date",
                )
                int_arr = (raw_i64 - _EPOCH_OFFSET_DAYS).astype(np.int32)
                int_arr[nat_mask] = _I32_NULL
                return cls(
                    ptr=FFI.init_vector_from_raw_buffer(r.TYPE_DATE, len(int_arr), int_arr.data)
                )
            # Any other resolution -> convert to ns -> Timestamp
            ns_view = _cast_temporal(arr, "datetime64[ns]").view(np.int64)
            nat_mask = ns_view == _I64_NULL
            _check_range(
                ns_view,
                ~nat_mask,
                int(_I64_NULL) + 1 + _EPOCH_OFFSET_NS,
                np.iinfo(np.int64).max,
                "Timestamp",
            )
            ns_arr = ns_view.copy()
            ns_arr[~nat_mask] -= _EPOCH_OFFSET_NS
            # NaT positions keep int64 min (= rayforce null sentinel)
            return cls(
                ptr=FFI.init_vector_from_raw_buffer(r.TYPE_TIMESTAMP, len(ns_arr), ns_arr.data)
            )

        # timedelta64 with ray_type=Timespan -> Timespan (int64 nanoseconds).
        # This is the inverse of Vector.to_numpy() on a Timespan vector.
        if arr.dtype.kind == "m" and type_code == r.TYPE_TIMESPAN:
            # Range-checked before scaling; NaT maps to the null sentinel.
            ns_arr, nat_mask = _timedelta64_to_timespan_ns(arr)
            vec = cls(
                ptr=FFI.init_vector_from_raw_buffer(r.TYPE_TIMESPAN, len(ns_arr), ns_arr.data)
            )
            _apply_null_mask(vec, nat_mask)
            return vec

        # timedelta64 -> Time (milliseconds since midnight). This stays the
        # default for backward compatibility; pass ray_type=Timespan for
        # durations, which keeps nanoseconds and the full int64 range.
        if arr.dtype.kind == "m":
            arr_ms = _cast_temporal(arr, "timedelta64[ms]")
            raw_i64 = arr_ms.view(np.int64)
            nat_mask = raw_i64 == _I64_NULL
            _check_range(raw_i64, ~nat_mask, int(_I32_NULL) + 1, np.iinfo(np.int32).max, "Time")
            int_arr = raw_i64.astype(np.int32)
            int_arr[nat_mask] = _I32_NULL
            return cls(ptr=FFI.init_vector_from_raw_buffer(r.TYPE_TIME, len(int_arr), int_arr.data))

        # String/object arrays
        if arr.dtype.kind in ("U", "S", "O"):
            items = arr.tolist()
            if arr.dtype.kind == "S":
                try:
                    items = [x.decode() for x in items]
                except UnicodeDecodeError as e:
                    raise errors.RayforceInitError(f"Bytes array is not valid UTF-8: {e}") from e
            if arr.dtype.kind == "O":
                # Object arrays carry anything: accept all-str or all-UUID (None is
                # a null), and name the offender instead of failing deep in C.
                first = next((x for x in items if x is not None), None)
                want: type = uuid.UUID if isinstance(first, uuid.UUID) else str
                for x in items:
                    if x is not None and not isinstance(x, want):
                        raise errors.RayforceInitError(
                            f"Object array must hold only {want.__name__} values (or None), "
                            f"got {type(x).__name__}; pass a typed array or ray_type"
                        )
                if want is uuid.UUID:
                    from rayforce.types.scalars.other.guid import GUID

                    return cls(items=items, ray_type=GUID)
            return cls(items=items, ray_type=Symbol)

        raise errors.RayforceInitError(
            f"Cannot infer ray_type from numpy dtype '{arr.dtype.name}'. "
            f"Supported: {list(_NUMPY_TO_RAY.keys())}, datetime64, timedelta64, and string arrays. "
            f"Pass ray_type explicitly."
        )
