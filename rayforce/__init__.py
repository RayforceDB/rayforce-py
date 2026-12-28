"""
Python bindings for RayforceDB
"""

import ctypes
import os
from pathlib import Path
import sys

from rayforce import _rayforce_c
from rayforce.ffi import FFI

FFI.init_runtime()

if hasattr(os, "register_at_fork"):
    # A forked child has none of the pool's worker threads (multiprocessing's
    # "fork" start method, os.fork); without this it crashes on large data.
    # A child forked from another thread cannot run rayforce at all, and
    # fork_child makes its error say so.
    os.register_at_fork(before=_rayforce_c.pool_stop, after_in_child=_rayforce_c.fork_child)

version = "3.0.0"

if sys.platform == "linux" or sys.platform == "darwin":
    lib_name = "_rayforce_c.so"
elif sys.platform == "win32":
    lib_name = "rayforce.dll"
else:
    raise ImportError(f"Platform not supported: {sys.platform}")

lib_path = Path(__file__).resolve().parent / lib_name
if lib_path.exists():
    try:
        ctypes.CDLL(str(lib_path), mode=ctypes.RTLD_GLOBAL)
    except Exception as e:
        raise ImportError(f"Error loading CDLL: {e}") from e
else:
    raise ImportError(
        f"""
        Unable to load library - binaries are not compiled: \n
            - {lib_path} - Compiled: {lib_path.exists()}\n
        Try to reinstall the library.
        """,
    )


from .errors import (  # noqa: E402
    RayforceArityError,
    RayforceConversionError,
    RayforceDomainError,
    RayforceError,
    RayforceEvaluationError,
    RayforceIndexError,
    RayforceInitError,
    RayforceLengthError,
    RayforceLimitError,
    RayforceNYIError,
    RayforceOkError,
    RayforceOSError,
    RayforceParseError,
    RayforcePartedTableError,
    RayforceQueryCompilationError,
    RayforceTCPError,
    RayforceThreadError,
    RayforceTypeError,
    RayforceTypeRegistryError,
    RayforceUserError,
    RayforceValueError,
)
from .types import (  # noqa: E402
    B8,
    F32,
    F64,
    GUID,
    I16,
    I32,
    I64,
    U8,
    Column,
    Date,
    Dict,
    Expression,
    Fn,
    List,
    Null,
    Operation,
    QuotedSymbol,
    String,
    Symbol,
    Table,
    TableColumnInterval,
    Time,
    Timespan,
    Timestamp,
    Vector,
)
from .utils import (  # noqa: E402
    eval_obj,
    eval_str,
    python_to_ray,
    ray_to_python,
)

try:
    core_version = String(eval_str("(.sys.build)")["version"]).to_python()
except Exception:
    core_version = "unknown"

# Imported last: rayforce.network.tcp depends on the fully-initialized package
# (rayforce.utils / rayforce.errors), so this must follow the type/util imports.
from .network import TCPClient, TCPServer  # noqa: E402

__all__ = [
    "B8",
    "F32",
    "F64",
    "GUID",
    "I16",
    "I32",
    "I64",
    "U8",
    "Column",
    "Date",
    "Dict",
    "Expression",
    "Fn",
    "List",
    "Null",
    "Operation",
    "QuotedSymbol",
    "RayforceArityError",
    "RayforceConversionError",
    "RayforceDomainError",
    "RayforceError",
    "RayforceEvaluationError",
    "RayforceIndexError",
    "RayforceInitError",
    "RayforceLengthError",
    "RayforceLimitError",
    "RayforceNYIError",
    "RayforceOSError",
    "RayforceOkError",
    "RayforceParseError",
    "RayforcePartedTableError",
    "RayforceQueryCompilationError",
    "RayforceTCPError",
    "RayforceThreadError",
    "RayforceTypeError",
    "RayforceTypeRegistryError",
    "RayforceUserError",
    "RayforceValueError",
    "String",
    "Symbol",
    "TCPClient",
    "TCPServer",
    "Table",
    "TableColumnInterval",
    "Time",
    "Timespan",
    "Timestamp",
    "Vector",
    "core_version",
    "eval_obj",
    "eval_str",
    "python_to_ray",
    "ray_to_python",
    "version",
]
