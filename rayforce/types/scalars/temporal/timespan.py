from __future__ import annotations

import datetime as dt

from rayforce import _rayforce_c as r
from rayforce.ffi import FFI
from rayforce.types.base import Scalar
from rayforce.types.registry import TypeRegistry


class Timespan(Scalar):
    """
    Represents a duration at nanosecond resolution (e.g. the difference of
    two timestamps).

    Stored as a signed int64 count of nanoseconds, so it covers about
    +/-106751 days; building one from a larger ``timedelta`` raises
    ``OverflowError``. ``to_python`` exposes it as a ``timedelta``
    (microsecond precision, sub-microsecond nanos are truncated toward zero,
    so ``Timespan(-1)`` and ``Timespan(1)`` both read as ``timedelta(0)``).
    Use ``to_nanos`` for the exact value.
    """

    type_code = -r.TYPE_TIMESPAN
    ray_name = "timespan"

    def _create_from_value(self, value: dt.timedelta | int) -> r.RayObject:
        return FFI.init_timespan(value)

    def to_python(self) -> dt.timedelta:
        ns = FFI.read_timespan(self.ptr)
        # Truncate toward zero; plain // would floor negatives (-1ns -> -1us).
        micros = ns // 1000 if ns >= 0 else -(-ns // 1000)
        return dt.timedelta(microseconds=micros)

    def to_nanos(self) -> int:
        return FFI.read_timespan(self.ptr)


TypeRegistry.register(-r.TYPE_TIMESPAN, Timespan)
