"""Regression tests for the numpy integration's failure modes: type confusion,
byte order, nulls, out-of-range temporals, ragged tables."""

from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import uuid
import warnings

import numpy as np
import pytest

import rayforce
from rayforce import Column, errors
from rayforce import types as t
from rayforce.types.null import Null
from rayforce.types.scalars.numeric.float32 import F32

I64_MIN = np.iinfo(np.int64).min


@pytest.mark.parametrize("dtype", [">i2", ">i4", ">i8", ">f4", ">f8"])
def test_big_endian_values_survive(dtype):
    arr = np.array([1, -2, 300], dtype=dtype)
    assert t.Vector.from_numpy(arr).to_numpy().tolist() == [1, -2, 300]


def test_big_endian_datetime():
    arr = np.array(["2020-01-01", "2021-06-15"], dtype=">M8[D]")
    assert t.Vector.from_numpy(arr).to_numpy().tolist() == arr.tolist()


def test_non_canonical_bool_bytes_are_normalised():
    arr = np.array([2, 255, 0, 1], dtype=np.uint8).view(bool)
    back = t.Vector.from_numpy(arr).to_numpy()
    assert back.view(np.uint8).tolist() == [1, 1, 0, 1]


@pytest.mark.parametrize("ray_type", [t.Date, t.Time, t.Timestamp])
@pytest.mark.parametrize(
    "arr",
    [
        np.array(["a", "b"], dtype=object),
        np.array(["a", "b"]),
        np.array([object()], dtype=object),
    ],
)
def test_ray_type_never_reinterprets_foreign_bytes(ray_type, arr):
    # Used to copy the array's raw bytes (PyObject pointers, UCS4) as temporals.
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(arr, ray_type=ray_type)


def test_ray_type_temporal_from_wider_int_casts_values():
    v = t.Vector.from_numpy(np.array([0, 1, 366], dtype=np.int64), ray_type=t.Date)
    assert (
        v.to_numpy().tolist()
        == np.array(["2000-01-01", "2000-01-02", "2001-01-01"], dtype="M8[D]").tolist()
    )
    v = t.Vector.from_numpy(np.array([5, 6], dtype=np.int32), ray_type=t.Timestamp)
    assert len(v) == 2
    assert v.to_numpy().astype(np.int64).tolist() == [946684800000000005, 946684800000000006]


@pytest.mark.parametrize("ray_type", [t.Symbol, t.String])
def test_ray_type_string_like(ray_type):
    v = t.Vector.from_numpy(np.array(["a", "bb"]), ray_type=ray_type)
    assert v.to_numpy().tolist() == ["a", "bb"]


@pytest.mark.parametrize("ray_type", [t.List, t.Table, t.Dict, "I64", 1.5, 10**12, True])
def test_ray_type_invalid(ray_type):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(np.arange(3), ray_type=ray_type)


@pytest.mark.parametrize(
    "items",
    [
        [1, 2],
        ["a", 1],
        [1.5],
        [b"x"],
        [[1, 2]],
        [object()],
        [uuid.uuid4(), "x"],
        ["x", uuid.uuid4()],
    ],
)
def test_object_array_with_unsupported_values(items):
    arr = np.empty(len(items), dtype=object)
    arr[:] = items
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(arr)


def test_object_array_none_is_null():
    v = t.Vector.from_numpy(np.array(["a", None, "b"], dtype=object))
    assert v[1] is Null
    assert v.to_list() == ["a", Null, "b"]
    assert v.to_numpy().tolist() == ["a", "", "b"]

    u = uuid.uuid4()
    g = t.Vector.from_numpy(np.array([u, None], dtype=object))
    assert g.to_numpy().tolist() == [u, None]


def test_empty_string_roundtrip():
    arr = np.array(["", "a", ""])
    assert t.Vector.from_numpy(arr).to_numpy().tolist() == ["", "a", ""]
    assert t.String("").to_numpy().dtype.kind == "U"


def test_masked_array_rejected():
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(np.ma.array([1, 2, 3], mask=[0, 1, 0]))
    # nothing masked: fine
    assert len(t.Vector.from_numpy(np.ma.array([1, 2, 3]))) == 3


@pytest.mark.parametrize(
    "arr",
    [
        np.array([2**31], dtype="m8[ms]"),
        np.array([-(2**31) - 5], dtype="m8[ms]"),
        np.array([2**40], dtype="M8[D]"),
        np.array([I64_MIN + 5], dtype="M8[ns]"),  # underflows the 2000-01-01 epoch shift
    ],
)
def test_temporal_out_of_range_raises(arr):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(arr)


@pytest.mark.parametrize("dtype", ["M8[D]", "M8[ns]", "M8[s]", "m8[ms]"])
def test_nat_roundtrip_bulk(dtype):
    # 200k elements: per-element null handling made this take seconds.
    arr = np.arange(200_000).astype(dtype)
    arr[::3] = "NaT"
    v = t.Vector.from_numpy(arr)
    assert v[0] is Null
    assert v[1] is not Null
    back = v.to_numpy()
    assert np.array_equal(back, arr.astype(back.dtype), equal_nan=True)


def test_sentinels_are_flagged_as_nulls():
    # The engine reads NaN / INT_MIN as null only when the vector is flagged.
    assert t.Vector.from_numpy(np.array([1.0, np.nan]))[1] is Null
    assert t.Vector.from_numpy(np.array([1, I64_MIN]))[1] is Null
    v = t.Vector.from_numpy(np.array([1, I64_MIN, 3]))
    assert v.to_list() == [1, Null, 3]
    assert v.to_numpy().tolist() == [1, I64_MIN, 3]


def test_null_mask_matches_element_access():
    v = t.Vector([1.5, None, 2.5], ray_type=t.F64)
    assert v.to_list() == [1.5, Null, 2.5]
    assert t.Vector([1, 2, 3], ray_type=t.I64).to_list() == [1, 2, 3]


def test_ragged_table_rejected():
    with pytest.raises(errors.RayforceError):
        t.Table.from_dict({"a": np.arange(5), "b": np.arange(3.0)})
    with pytest.raises(errors.RayforceError):
        t.Table({"a": [1, 2, 3, 4, 5], "b": []})
    with pytest.raises(errors.RayforceError):
        t.Table({"a": t.Vector.from_numpy(np.arange(3)), "b": t.I64(5)})


def test_f32_column_row_access():
    tb = t.Table.from_dict({"k": np.arange(3), "v": np.array([1.5, 2.5, 3.5], dtype="f4")})
    row = tb.at_row(1)
    assert isinstance(row["v"], F32)
    assert row["v"].value == 2.5
    assert row.to_python() == {"k": 1, "v": 2.5}


def test_table_roundtrip_with_nulls():
    ts = np.array(["NaT", "2020-01-01", "2021-01-01"], dtype="M8[ns]")
    tb = t.Table.from_dict(
        {"k": np.array(["", "a", "b"]), "ts": ts, "v": np.array([np.nan, 1.0, 2.0])}
    )
    assert tb.at_row(0)["ts"] is Null
    assert np.array_equal(tb.at_column("ts").to_numpy(), ts, equal_nan=True)
    assert tb.at_column("k").to_numpy().tolist() == ["", "a", "b"]
    res = tb.select("*").where(Column("v") > 0).execute()
    assert res.shape() == (2, 3)


def test_raw_buffer_length_overflow():
    from rayforce import _rayforce_c as r

    for length in (2**61, 2**62, 2**63 - 1):
        with pytest.raises((ValueError, RuntimeError)):
            r.init_vector_from_raw_buffer(r.TYPE_I64, length, b"\0" * 8)


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_fork_after_parallel_work():
    # The child of a fork has no pool worker threads; it used to die on its
    # first parallel-sized operation (multiprocessing's "fork" start method).
    arr = np.random.rand(1_000_000)
    t.Vector.from_numpy(arr).sum()  # starts the pool in the parent
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            signal.alarm(60)
            total = t.Vector.from_numpy(arr).sum().value
            code = 0 if abs(total - arr.sum()) < 1e-3 else 2
        finally:
            os._exit(code)
    _, status = os.waitpid(pid, 0)
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status
    # the parent keeps working after the fork
    assert abs(t.Vector.from_numpy(arr).sum().value - arr.sum()) < 1e-3


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_fork_from_another_thread_says_why():
    # The runtime is bound to the thread that initialised it; a child forked
    # from another thread has no such thread, so rayforce refuses there. The
    # error used to be the generic "other thread" one, which names nothing the
    # child did. The parent is unaffected.
    arr = np.random.rand(1_000_000)
    t.Vector.from_numpy(arr).sum()
    status = {}

    def fork_here():
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                signal.alarm(60)
                t.Vector.from_numpy(arr).sum()
                code = 2  # it ran: unexpected
            except RuntimeError as e:
                code = 0 if "forked from a thread" in str(e) else 3
            finally:
                os._exit(code)
        status["s"] = os.waitpid(pid, 0)[1]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)  # fork with threads
        th = threading.Thread(target=fork_here)
        th.start()
        th.join()
    s = status["s"]
    assert os.WIFEXITED(s) and os.WEXITSTATUS(s) == 0, s
    assert abs(t.Vector.from_numpy(arr).sum().value - arr.sum()) < 1e-3


def test_import_under_dev_mode():
    # Dev mode fills freed memory with a pattern; a read-after-free in list
    # construction made `import rayforce` segfault under it.
    root = Path(rayforce.__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, "-X", "dev", "-W", "ignore", "-c", "import rayforce"],
        env={**os.environ, "PYTHONPATH": str(root)},
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr[-500:]


@pytest.mark.parametrize("ray_type", [t.B8, t.I64, t.GUID, t.String])
def test_absurd_vector_length_raises(ray_type):
    # The core allocator trapped on x86_64 for sizes past the address space.
    with pytest.raises(MemoryError):
        t.Vector(length=2**62, ray_type=ray_type)


@pytest.mark.parametrize(
    "arr",
    [
        np.array(["3000-01-01"], dtype="M8[us]"),
        np.array([2**40], dtype="M8[s]"),
        np.array([2**45], dtype="m8[h]"),
        np.array([2**62], dtype="M8[Y]"),
        np.array(["NaT", "3000-01-01"], dtype="M8[us]"),
    ],
)
def test_temporal_unit_overflow_is_init_error(arr):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(arr)


def test_temporal_ray_type_is_checked_and_honoured():
    days = np.array(["2020-01-01", "NaT"], dtype="M8[D]")
    for bad in ("zzz", t.I64):
        with pytest.raises(errors.RayforceInitError):
            t.Vector.from_numpy(days, ray_type=bad)
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(np.array([1], dtype="m8[s]"), ray_type=t.I64)

    as_ts = t.Vector.from_numpy(days, ray_type=t.Timestamp).to_numpy()
    assert as_ts.dtype == "M8[ns]"
    assert as_ts[0] == np.datetime64("2020-01-01")
    assert np.isnat(as_ts[1])
    stamps = np.array(["2020-01-01T05:00"], dtype="M8[ns]")
    assert t.Vector.from_numpy(stamps, ray_type=t.Date).to_numpy()[0] == np.datetime64("2020-01-01")


@pytest.mark.parametrize(
    "arr, ray_type",
    [
        (np.array([2**40, 2]), t.Date),
        (np.array([2**31, 2]), t.Time),
        (np.array([300, 2]), t.U8),
        (np.array([1.0, np.nan]), t.I64),
        (np.array([2.0**63]), t.I64),
        (np.array([2**63], dtype="u8"), t.I64),
    ],
)
def test_explicit_ray_type_does_not_wrap(arr, ray_type):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(arr, ray_type=ray_type)


def test_explicit_ray_type_in_range_still_casts():
    assert t.Vector.from_numpy(np.array([1, -5]), ray_type=t.I16).to_list() == [1, -5]
    assert t.Vector.from_numpy(np.array([1.0, -5.0]), ray_type=t.I64).to_list() == [1, -5]


@pytest.mark.parametrize("ray_type", [t.Symbol, None])
def test_non_utf8_bytes_is_init_error(ray_type):
    with pytest.raises(errors.RayforceInitError):
        t.Vector.from_numpy(np.array([b"a", b"\xff"]), ray_type=ray_type)


@pytest.mark.parametrize("ray_type", [t.I64, t.B8, t.List])
def test_vector_length_past_physical_memory_raises(ray_type):
    with pytest.raises(MemoryError):
        t.Vector(length=2**42, ray_type=ray_type)
