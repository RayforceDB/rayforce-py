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

    ``to_python`` exposes it as a ``timedelta`` (microsecond precision,
    sub-microsecond nanos are truncated).
    """

    type_code = -r.TYPE_TIMESPAN
    ray_name = "timespan"

    def _create_from_value(self, value: dt.timedelta | int) -> r.RayObject:
        return FFI.init_timespan(value)

    def to_python(self) -> dt.timedelta:
        return dt.timedelta(microseconds=FFI.read_timespan(self.ptr) // 1000)

    def to_nanos(self) -> int:
        return FFI.read_timespan(self.ptr)


TypeRegistry.register(-r.TYPE_TIMESPAN, Timespan)
