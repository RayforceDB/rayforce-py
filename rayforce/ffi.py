from __future__ import annotations

import typing as t

from rayforce import _rayforce_c as r
from rayforce import errors


class FFI:
    @staticmethod
    @errors.error_handler
    def init_i16(value: int) -> r.RayObject:
        return r.init_i16(value)

    @staticmethod
    @errors.error_handler
    def init_i32(value: int) -> r.RayObject:
        return r.init_i32(value)

    @staticmethod
    @errors.error_handler
    def init_i64(value: int) -> r.RayObject:
        return r.init_i64(value)

    @staticmethod
    @errors.error_handler
    def init_f64(value: float) -> r.RayObject:
        return r.init_f64(value)

    @staticmethod
    @errors.error_handler
    def init_u8(value: int) -> r.RayObject:
        return r.init_u8(value)

    @staticmethod
    @errors.error_handler
    def init_b8(value: bool) -> r.RayObject:
        return r.init_b8(value)

    @staticmethod
    @errors.error_handler
    def init_symbol(value: str) -> r.RayObject:
        return r.init_symbol(value)

    @staticmethod
    @errors.error_handler
    def init_date(value: t.Any) -> r.RayObject:
        return r.init_date(value)

    @staticmethod
    @errors.error_handler
    def init_time(value: t.Any) -> r.RayObject:
        return r.init_time(value)

    @staticmethod
    @errors.error_handler
    def init_timestamp(value: t.Any) -> r.RayObject:
        return r.init_timestamp(value)

    @staticmethod
    @errors.error_handler
    def init_timespan(value: t.Any) -> r.RayObject:
        return r.init_timespan(value)

    @staticmethod
    @errors.error_handler
    def init_guid(value: t.Any) -> r.RayObject:
        return r.init_guid(value)

    @staticmethod
    @errors.error_handler
    def init_string(value: str) -> r.RayObject:
        return r.init_string(value)

    @staticmethod
    @errors.error_handler
    def read_i16(obj: r.RayObject) -> int:
        return r.read_i16(obj)

    @staticmethod
    @errors.error_handler
    def read_i32(obj: r.RayObject) -> int:
        return r.read_i32(obj)

    @staticmethod
    @errors.error_handler
    def read_i64(obj: r.RayObject) -> int:
        return r.read_i64(obj)

    @staticmethod
    @errors.error_handler
    def read_f64(obj: r.RayObject) -> float:
        return r.read_f64(obj)

    @staticmethod
    @errors.error_handler
    def read_u8(obj: r.RayObject) -> int:
        return r.read_u8(obj)

    @staticmethod
    @errors.error_handler
    def read_b8(obj: r.RayObject) -> bool:
        return r.read_b8(obj)

    @staticmethod
    @errors.error_handler
    def read_string(obj: r.RayObject) -> str:
        return r.read_string(obj)

    @staticmethod
    @errors.error_handler
    def read_symbol(obj: r.RayObject) -> str:
        return r.read_symbol(obj)

    @staticmethod
    @errors.error_handler
    def read_date(obj: r.RayObject) -> t.Any:
        return r.read_date(obj)

    @staticmethod
    @errors.error_handler
    def read_time(obj: r.RayObject) -> t.Any:
        return r.read_time(obj)

    @staticmethod
    @errors.error_handler
    def read_timestamp(obj: r.RayObject) -> t.Any:
        return r.read_timestamp(obj)

    @staticmethod
    @errors.error_handler
    def read_timespan(obj: r.RayObject) -> t.Any:
        return r.read_timespan(obj)

    @staticmethod
    @errors.error_handler
    def read_guid(obj: r.RayObject) -> t.Any:
        return r.read_guid(obj)

    @staticmethod
    @errors.error_handler
    def init_vector(type_code: int, length_or_items: int | t.Sequence[t.Any]) -> r.RayObject:
        return r.init_vector(type_code, length_or_items)

    @staticmethod
    @errors.error_handler
    def init_vector_from_arrow_array(type_code: int, arrow_array: t.Any) -> r.RayObject:
        return r.init_vector_from_arrow_array(type_code, arrow_array)

    @staticmethod
    @errors.error_handler
    def init_vector_from_raw_buffer(type_code: int, length: int, buffer: t.Any) -> r.RayObject:
        return r.init_vector_from_raw_buffer(type_code, length, buffer)

    @staticmethod
    @errors.error_handler
    def init_list(item: list[t.Any]) -> r.RayObject:
        return r.init_list(item)

    @staticmethod
    @errors.error_handler
    def init_dict(keys: r.RayObject, values: r.RayObject) -> r.RayObject:
        return r.init_dict(keys, values)

    @staticmethod
    @errors.error_handler
    def init_table(columns: r.RayObject, values: r.RayObject) -> r.RayObject:
        return r.init_table(columns, values)

    @staticmethod
    @errors.error_handler
    def push_obj(iterable: r.RayObject, ptr: r.RayObject) -> None:
        return r.push_obj(iterable, ptr)

    @staticmethod
    @errors.error_handler
    def insert_obj(iterable: r.RayObject, idx: int, ptr: r.RayObject) -> None:
        return r.insert_obj(iterable, idx, ptr)

    @staticmethod
    @errors.error_handler
    def at_idx(iterable: r.RayObject, idx: int) -> r.RayObject:
        return r.at_idx(iterable, idx)

    @staticmethod
    @errors.error_handler
    def get_obj_length(obj: r.RayObject) -> int:
        return r.get_obj_length(obj)

    @staticmethod
    @errors.error_handler
    def get_table_keys(table: r.RayObject) -> r.RayObject:
        return r.table_keys(table)

    @staticmethod
    @errors.error_handler
    def get_table_values(table: r.RayObject) -> r.RayObject:
        return r.table_values(table)

    @staticmethod
    @errors.error_handler
    def repr_table(table: r.RayObject) -> str:
        return r.repr_table(table)

    @staticmethod
    @errors.error_handler
    def dict_get(dict_: r.RayObject, key: r.RayObject) -> r.RayObject:
        return r.dict_get(dict_, key)

    @staticmethod
    @errors.error_handler
    def get_dict_keys(dict_: r.RayObject) -> r.RayObject:
        return r.dict_keys(dict_)

    @staticmethod
    @errors.error_handler
    def get_dict_values(dict_: r.RayObject) -> r.RayObject:
        return r.dict_values(dict_)

    @staticmethod
    @errors.error_handler
    def update(query: r.RayObject) -> r.RayObject:
        return r.update(query)

    @staticmethod
    @errors.error_handler
    def insert(table: r.RayObject, data: r.RayObject) -> r.RayObject:
        return r.insert(table, data)

    @staticmethod
    @errors.error_handler
    def upsert(table: r.RayObject, keys: r.RayObject, data: r.RayObject) -> r.RayObject:
        return r.upsert(table, keys, data)

    @staticmethod
    @errors.error_handler
    def read_csv(schema: r.RayObject | None, path: r.RayObject) -> r.RayObject:
        return r.read_csv(schema, path)

    @staticmethod
    @errors.error_handler
    def write_csv(table: r.RayObject, path: r.RayObject) -> r.RayObject:
        return r.write_csv(table, path)

    @staticmethod
    @errors.error_handler
    def set_splayed(
        dir_: r.RayObject, table: r.RayObject, sym_path: r.RayObject | None
    ) -> r.RayObject:
        return r.set_splayed(dir_, table, sym_path)

    @staticmethod
    @errors.error_handler
    def get_splayed(dir_: r.RayObject, sym_path: r.RayObject | None) -> r.RayObject:
        return r.get_splayed(dir_, sym_path)

    @staticmethod
    @errors.error_handler
    def get_parted(root: r.RayObject, name: r.RayObject) -> r.RayObject:
        return r.get_parted(root, name)

    @staticmethod
    @errors.error_handler
    def eval_str(obj: r.RayObject) -> r.RayObject:
        return r.eval_str(obj)

    @staticmethod
    @errors.error_handler
    def eval_obj(obj: r.RayObject) -> r.RayObject:
        return r.eval_obj(obj)

    @staticmethod
    @errors.error_handler
    def quote(obj: r.RayObject) -> r.RayObject:
        return r.quote(obj)

    @staticmethod
    @errors.error_handler
    def rc_obj(obj: r.RayObject) -> int:
        return r.rc_obj(obj)

    @staticmethod
    @errors.error_handler
    def obj_addr(obj: r.RayObject) -> int:
        return r.obj_addr(obj)

    @staticmethod
    @errors.error_handler
    def binary_set(name: r.RayObject, obj: r.RayObject) -> None:
        return r.binary_set(name, obj)

    @staticmethod
    @errors.error_handler
    def env_get_internal_fn_by_name(name: str) -> r.RayObject:
        return r.env_get_internal_fn_by_name(name)

    @staticmethod
    @errors.error_handler
    def env_get_internal_name_by_fn(obj: r.RayObject) -> str:
        return r.env_get_internal_name_by_fn(obj)

    @staticmethod
    @errors.error_handler
    def set_obj_attrs(obj: r.RayObject, attr: int) -> None:
        return r.set_obj_attrs(obj, attr)

    @staticmethod
    @errors.error_handler
    def get_error_obj(error_obj: r.RayObject) -> r.RayObject:
        return r.get_error_obj(error_obj)

    @staticmethod
    @errors.error_handler
    def ser_obj(obj: r.RayObject) -> r.RayObject:
        """Serialize RayObject to binary format with IPC header."""
        return r.ser_obj(obj)

    @staticmethod
    @errors.error_handler
    def de_obj(obj: r.RayObject) -> r.RayObject:
        """Deserialize binary format with IPC header to RayObject."""
        return r.de_obj(obj)

    @staticmethod
    @errors.error_handler
    def read_u8_vector(obj: r.RayObject) -> bytes:
        """Read U8 vector as Python bytes."""
        return r.read_u8_vector(obj)

    @staticmethod
    @errors.error_handler
    def read_vector_raw(obj: r.RayObject) -> bytes:
        return r.read_vector_raw(obj)

    @staticmethod
    @errors.error_handler
    def vec_is_null(vec: r.RayObject, idx: int) -> bool:
        return r.vec_is_null(vec, idx)

    @staticmethod
    @errors.error_handler
    def vec_set_null(vec: r.RayObject, idx: int, is_null: bool) -> None:
        return r.vec_set_null(vec, idx, is_null)

    @staticmethod
    @errors.error_handler
    def vec_slice(vec: r.RayObject, offset: int, length: int) -> r.RayObject:
        return r.vec_slice(vec, offset, length)

    @staticmethod
    @errors.error_handler
    def set_obj(obj: r.RayObject, idx: r.RayObject, value: r.RayObject) -> None:
        return r.set_obj(obj, idx, value)

    @staticmethod
    @errors.error_handler
    def init_runtime() -> None:
        r.init_runtime()

    @staticmethod
    @errors.error_handler
    def ipc_connect(host: str, port: int, user: str = "", password: str = "") -> int:
        return r.ipc_connect(host, port, user, password)

    @staticmethod
    @errors.error_handler
    def ipc_close(handle: int) -> None:
        return r.ipc_close(handle)

    @staticmethod
    @errors.error_handler
    def ipc_send(handle: int, msg: r.RayObject) -> r.RayObject:
        return r.ipc_send(handle, msg)

    @staticmethod
    @errors.error_handler
    def ipc_send_async(handle: int, msg: r.RayObject) -> None:
        return r.ipc_send_async(handle, msg)

    @staticmethod
    @errors.error_handler
    def ipc_server_init(port: int) -> int:
        return r.ipc_server_init(port)

    @staticmethod
    @errors.error_handler
    def ipc_server_poll(server: int, timeout_ms: int) -> int:
        return r.ipc_server_poll(server, timeout_ms)

    @staticmethod
    @errors.error_handler
    def ipc_server_destroy(server: int) -> None:
        return r.ipc_server_destroy(server)

    @staticmethod
    @errors.error_handler
    def get_obj_type(obj: r.RayObject) -> int:
        return r.get_obj_type(obj)
