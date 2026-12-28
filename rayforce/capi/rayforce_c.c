#include "rayforce_c.h"
#include <pthread.h>
#include <stdlib.h>

ray_runtime_t *g_runtime = NULL;

// Objects dropped from non-main threads (asyncio) are queued here and processed
// later
static pthread_mutex_t g_dealloc_mutex = PTHREAD_MUTEX_INITIALIZER;
static unsigned long g_main_thread_id = 0; // main thread ID
/* Set in a child forked from a thread other than g_main_thread_id: the
 * runtime's state belongs to a thread the child does not have. */
static int g_forked_off_thread = 0;

static ray_t **g_dealloc_queue = NULL;
static size_t g_dealloc_queue_size = 0;
static size_t g_dealloc_queue_capacity = 0;

static void queue_for_dealloc(ray_t *obj) {
  pthread_mutex_lock(&g_dealloc_mutex);
  if (g_dealloc_queue_size >= g_dealloc_queue_capacity) {
    size_t new_capacity =
        g_dealloc_queue_capacity == 0 ? 16 : g_dealloc_queue_capacity * 2;
    ray_t **new_queue =
        realloc(g_dealloc_queue, new_capacity * sizeof(ray_t *));
    if (new_queue == NULL) {
      pthread_mutex_unlock(&g_dealloc_mutex);
      return;
    }
    g_dealloc_queue = new_queue;
    g_dealloc_queue_capacity = new_capacity;
  }
  g_dealloc_queue[g_dealloc_queue_size++] = obj;
  pthread_mutex_unlock(&g_dealloc_mutex);
}

static void process_deferred_dealloc(void) {
  pthread_mutex_lock(&g_dealloc_mutex);
  for (size_t i = 0; i < g_dealloc_queue_size; i++) {
    ray_release(g_dealloc_queue[i]);
  }
  g_dealloc_queue_size = 0;
  pthread_mutex_unlock(&g_dealloc_mutex);
}

int check_main_thread(void) {
  if (g_main_thread_id == 0) {
    PyErr_SetString(PyExc_RuntimeError, "runtime: not initialized");
    return 0;
  }

  if (g_forked_off_thread) {
    PyErr_SetString(PyExc_RuntimeError,
                    "runtime: this process was forked from a thread other "
                    "than the one that initialised rayforce, so rayforce "
                    "cannot run in it; fork from that thread, or use the "
                    "'spawn' or 'forkserver' multiprocessing start method");
    return 0;
  }

  if ((unsigned long)PyThread_get_thread_ident() != g_main_thread_id) {
    PyErr_SetString(PyExc_RuntimeError,
                    "runtime: cannot be called from threads other than the "
                    "initialization thread");
    return 0;
  }

  process_deferred_dealloc();
  return 1;
}

PyObject *raypy_init_runtime(PyObject *self, PyObject *args) {
  (void)self;
  (void)args;

  if (g_runtime != NULL) {
    PyErr_SetString(PyExc_RuntimeError, "runtime: already initialized");
    return NULL;
  }

  char *argv[] = {"py", "-i", "0", NULL};
  /* ray_runtime_create internally calls ray_heap_init, ray_sym_init,
   * and ray_lang_init (which calls ray_env_init). */
  ray_runtime_t *rt = ray_runtime_create(3, argv);
  if (rt == NULL) {
    PyErr_SetString(PyExc_RuntimeError,
                    "runtime: failed to initialize Rayforce");
    return NULL;
  }
  g_runtime = rt;

  g_main_thread_id = (unsigned long)PyThread_get_thread_ident();
  Py_RETURN_NONE;
}

PyObject *raypy_wrap_ray_object(ray_t *ray_obj) {
  if (ray_obj == NULL) {
    PyErr_SetString(PyExc_RuntimeError, "runtime: object cannot be null");
    return NULL;
  }

  /* v2 returns lazy DAG handles from ray_eval and graph-aware builtins.
   * The Python boundary always wants a concrete value — same contract
   * ray_eval_str enforces internally. ray_lazy_materialize is a no-op
   * for non-lazy inputs and consumes the lazy ref on success. */
  if (ray_is_lazy(ray_obj)) {
    ray_obj = ray_lazy_materialize(ray_obj);
    if (ray_obj == NULL) {
      PyErr_SetString(PyExc_RuntimeError,
                      "runtime: lazy materialization failed");
      return NULL;
    }
  }

  RayObject *result = (RayObject *)RayObjectType.tp_alloc(&RayObjectType, 0);
  if (result != NULL)
    result->obj = ray_obj;
  return (PyObject *)result;
}

/* Not in rayforce.h: declared by the core's internal core/pool.h, so check it
 * still exists, with this signature, at every core bump. */
void ray_pool_destroy(void);

/* fork() copies only the calling thread: the child inherits a worker pool
 * whose threads do not exist and dies on its first parallel dispatch. Stop
 * the workers before forking; parent and child each start a new pool lazily.
 * Registered through os.register_at_fork(before=...), so it must not raise.
 *
 * Only a fork from the initialisation thread needs it. A child forked from
 * any other thread cannot use rayforce at all (fork_child below), so its
 * inherited pool is never reached, and the parent's keeps running. */
static PyObject *raypy_pool_stop(PyObject *self, PyObject *args) {
  (void)self;
  (void)args;
  if (g_main_thread_id != 0 &&
      (unsigned long)PyThread_get_thread_ident() == g_main_thread_id)
    ray_pool_destroy();
  Py_RETURN_NONE;
}

/* os.register_at_fork(after_in_child=...). The runtime is bound to the thread
 * that initialised it, and a child forked from another thread does not have
 * that thread: every call would fail with the generic "other thread" error.
 * Mark the process so the error says why. Must not raise. */
static PyObject *raypy_fork_child(PyObject *self, PyObject *args) {
  (void)self;
  (void)args;
  if (g_main_thread_id != 0 &&
      (unsigned long)PyThread_get_thread_ident() != g_main_thread_id)
    g_forked_off_thread = 1;
  Py_RETURN_NONE;
}

static void RayObject_dealloc(RayObject *self) {
  if (self->obj != NULL && self->obj != RAY_NULL_OBJ) {
    // if gc deallocates objects from background threads, we need to ensure
    // that ray_release always called from the main thread.
    if (g_main_thread_id != 0 &&
        (unsigned long)PyThread_get_thread_ident() == g_main_thread_id) {
      ray_release(self->obj);
    } else {
      queue_for_dealloc(self->obj);
    }
  }
  Py_TYPE(self)->tp_free((PyObject *)self);
}

PyTypeObject RayObjectType = {
    PyVarObject_HEAD_INIT(NULL, 0).tp_name = "_rayforce_c.RayObject",
    .tp_basicsize = sizeof(RayObject),
    .tp_itemsize = 0,
    .tp_dealloc = (destructor)RayObject_dealloc,
    .tp_flags = Py_TPFLAGS_DEFAULT,
    .tp_doc = "RayObject objects",
    .tp_methods = NULL,
    .tp_new = PyType_GenericNew,
};

PyMODINIT_FUNC PyInit__rayforce_c(void);

static PyMethodDef rayforce_methods[] = {
    {"init_i16", raypy_init_i16, METH_VARARGS, "Create a new i16 object"},
    {"init_i32", raypy_init_i32, METH_VARARGS, "Create a new i32 object"},
    {"init_i64", raypy_init_i64, METH_VARARGS, "Create a new i64 object"},
    {"init_f64", raypy_init_f64, METH_VARARGS, "Create a new f64 object"},
    {"init_string", raypy_init_string, METH_VARARGS,
     "Create a new string object"},
    {"init_symbol", raypy_init_symbol, METH_VARARGS,
     "Create a new symbol object"},
    {"init_b8", raypy_init_b8, METH_VARARGS,
     "Create a new b8 (boolean) object"},
    {"init_u8", raypy_init_u8, METH_VARARGS, "Create a new u8 (byte) object"},
    {"init_date", raypy_init_date, METH_VARARGS, "Create a new date object"},
    {"init_time", raypy_init_time, METH_VARARGS, "Create a new time object"},
    {"init_timestamp", raypy_init_timestamp, METH_VARARGS,
     "Create a new timestamp object"},
    {"init_timespan", raypy_init_timespan, METH_VARARGS,
     "Create a new timespan object"},
    {"init_guid", raypy_init_guid, METH_VARARGS, "Create a new GUID object"},
    {"init_list", raypy_init_list, METH_VARARGS, "Create a new list object"},
    {"init_table", raypy_init_table, METH_VARARGS, "Create a new table object"},
    {"init_dict", raypy_init_dict, METH_VARARGS,
     "Create a new dictionary object"},
    {"init_vector", raypy_init_vector, METH_VARARGS,
     "Create a new vector object"},
    {"init_vector_from_arrow_array", raypy_init_vector_from_arrow_array,
     METH_VARARGS,
     "Create a new vector object from PyArrow Array (zero-copy Arrow buffer "
     "access)"},
    {"init_vector_from_raw_buffer", raypy_init_vector_from_raw_buffer,
     METH_VARARGS, "Create a new vector from raw buffer via bulk memcpy"},
    {"read_i16", raypy_read_i16, METH_VARARGS, "Read i16 value from object"},
    {"read_i32", raypy_read_i32, METH_VARARGS, "Read i32 value from object"},
    {"read_i64", raypy_read_i64, METH_VARARGS, "Read i64 value from object"},
    {"read_f64", raypy_read_f64, METH_VARARGS, "Read f64 value from object"},
    {"read_string", raypy_read_string, METH_VARARGS,
     "Read string value from object"},
    {"read_symbol", raypy_read_symbol, METH_VARARGS,
     "Read symbol value from object"},
    {"read_b8", raypy_read_b8, METH_VARARGS, "Read b8 value from object"},
    {"read_u8", raypy_read_u8, METH_VARARGS, "Read u8 value from object"},
    {"read_date", raypy_read_date, METH_VARARGS, "Read date value from object"},
    {"read_time", raypy_read_time, METH_VARARGS, "Read time value from object"},
    {"read_timestamp", raypy_read_timestamp, METH_VARARGS,
     "Read timestamp value from object"},
    {"read_timespan", raypy_read_timespan, METH_VARARGS,
     "Read timespan value from object"},
    {"read_guid", raypy_read_guid, METH_VARARGS, "Read GUID value from object"},
    {"table_keys", raypy_table_keys, METH_VARARGS, "Get table keys"},
    {"table_values", raypy_table_values, METH_VARARGS, "Get table values"},
    {"repr_table", raypy_repr_table, METH_VARARGS, "Format table"},
    {"dict_keys", raypy_dict_keys, METH_VARARGS, "Get dictionary keys"},
    {"dict_values", raypy_dict_values, METH_VARARGS, "Get dictionary values"},
    {"dict_get", raypy_dict_get, METH_VARARGS, "Get value from dictionary"},
    {"at_idx", raypy_at_idx, METH_VARARGS, "Get element at index"},
    {"insert_obj", raypy_insert_obj, METH_VARARGS, "Insert object at index"},
    {"push_obj", raypy_push_obj, METH_VARARGS,
     "Push object to the end of iterable"},
    {"set_obj", raypy_set_obj, METH_VARARGS, "Set object at index"},
    {"get_obj_length", raypy_get_obj_length, METH_VARARGS, "Get object length"},
    {"eval_str", raypy_eval_str, METH_VARARGS, "Evaluate string expression"},
    {"get_error_obj", raypy_get_error_obj, METH_VARARGS, "Get error object"},
    {"binary_set", raypy_binary_set, METH_VARARGS,
     "Set value to symbol or file"},
    {"env_get_internal_fn_by_name", raypy_env_get_internal_fn_by_name,
     METH_VARARGS, "Get internal function by name"},
    {"env_get_internal_name_by_fn", raypy_env_get_internal_name_by_fn,
     METH_VARARGS, "Get internal function name"},
    {"eval_obj", raypy_eval_obj, METH_VARARGS, "Evaluate object"},
    {"quote", raypy_quote, METH_VARARGS, "Quote (clone) object"},
    {"rc_obj", raypy_rc, METH_VARARGS, "Get reference count of object"},
    {"obj_addr", raypy_obj_addr, METH_VARARGS,
     "Get integer address of the underlying ray_t* (stable identity for "
     "primitive lookups)"},
    {"set_obj_attrs", raypy_set_obj_attrs, METH_VARARGS,
     "Set object attributes"},
    {"get_obj_type", raypy_get_obj_type, METH_VARARGS, "Get object type"},
    {"update", raypy_update, METH_VARARGS, "Perform UPDATE query"},
    {"insert", raypy_insert, METH_VARARGS, "Perform INSERT query"},
    {"upsert", raypy_upsert, METH_VARARGS, "Perform UPSERT query"},
    {"read_csv", raypy_read_csv, METH_VARARGS,
     "Read CSV file into table — (schema | None, path)"},
    {"write_csv", raypy_write_csv, METH_VARARGS,
     "Write table to CSV file — (table, path)"},
    {"set_splayed", raypy_set_splayed, METH_VARARGS,
     "Save table to a splayed directory — (dir_str, table, sym_path | None)"},
    {"get_splayed", raypy_get_splayed, METH_VARARGS,
     "Load splayed table — (dir_str, sym_path | None)"},
    {"get_parted", raypy_get_parted, METH_VARARGS,
     "Load partitioned table — (root_str, table_name_sym)"},
    {"init_runtime", raypy_init_runtime, METH_VARARGS,
     "Initialize Rayforce runtime"},
    {"ser_obj", raypy_ser_obj, METH_VARARGS,
     "Serialize RayObject to binary format"},
    {"de_obj", raypy_de_obj, METH_VARARGS,
     "Deserialize binary format to RayObject"},
    {"read_u8_vector", raypy_read_u8_vector, METH_VARARGS,
     "Read U8 vector as bytes"},
    {"read_vector_raw", raypy_read_vector_raw, METH_VARARGS,
     "Read numeric vector as raw bytes buffer"},
    {"vec_is_null", raypy_vec_is_null, METH_VARARGS,
     "Test whether a vector element is null via the v2 null bitmap"},
    {"vec_set_null", raypy_vec_set_null, METH_VARARGS,
     "Set a vector element's null bit in the v2 null bitmap"},
    {"pool_stop", raypy_pool_stop, METH_NOARGS,
     "Stop the worker pool; it restarts on the next parallel operation"},
    {"fork_child", raypy_fork_child, METH_NOARGS,
     "After fork, in the child: note a fork from a non-initialisation thread"},
    {"vec_slice", raypy_vec_slice, METH_VARARGS,
     "Zero-copy slice view of a vector — (vec, offset, length)"},
    {"ipc_connect", raypy_ipc_connect, METH_VARARGS,
     "Open a v2 IPC client connection: (host, port, [user], [password]) -> "
     "handle"},
    {"ipc_close", raypy_ipc_close, METH_VARARGS,
     "Close a v2 IPC client connection by handle"},
    {"ipc_send", raypy_ipc_send, METH_VARARGS,
     "Send a sync IPC request: (handle, msg) -> response"},
    {"ipc_send_async", raypy_ipc_send_async, METH_VARARGS,
     "Send a fire-and-forget IPC frame: (handle, msg)"},
    {"ipc_server_init", raypy_ipc_server_init, METH_VARARGS,
     "Bind a blocking IPC server on a port; returns an opaque server handle"},
    {"ipc_server_poll", raypy_ipc_server_poll, METH_VARARGS,
     "Poll the IPC server once: (server_handle, timeout_ms) -> events"},
    {"ipc_server_destroy", raypy_ipc_server_destroy, METH_VARARGS,
     "Shut down an IPC server bound by ipc_server_init"},
    {"kdb_connect", raypy_kdb_connect, METH_VARARGS,
     "Open a KDB+ IPC connection: (host, port, [user], [password], "
     "[timeout_ms]) -> handle"},
    {"kdb_close", raypy_kdb_close, METH_VARARGS,
     "Close a KDB+ IPC connection by handle"},
    {"kdb_send", raypy_kdb_send, METH_VARARGS,
     "Send a sync KDB+ request: (handle, msg) -> response"},

    {NULL, NULL, 0, NULL}};

static struct PyModuleDef rayforce_module = {
    PyModuleDef_HEAD_INIT, .m_name = "_rayforce_c",
    .m_doc = "Python C API bus to Rayforce", .m_size = -1,
    .m_methods = rayforce_methods};

static RayObject *g_null_obj = NULL;

PyMODINIT_FUNC PyInit__rayforce_c(void) {
  PyObject *m;

  if (PyType_Ready(&RayObjectType) < 0)
    return NULL;

  m = PyModule_Create(&rayforce_module);
  if (m == NULL)
    return NULL;

  Py_INCREF(&RayObjectType);

  // Make RayObjectType accessible from .RayObject
  if (PyModule_AddObject(m, "RayObject", (PyObject *)&RayObjectType) < 0) {
    Py_DECREF(&RayObjectType);
    Py_DECREF(m);
    return NULL;
  }

  /* Type codes — synced to rayforce2 include/rayforce.h */
  PyModule_AddIntConstant(m, "TYPE_LIST", RAY_LIST);
  PyModule_AddIntConstant(m, "TYPE_B8", RAY_BOOL);
  PyModule_AddIntConstant(m, "TYPE_U8", RAY_U8);
  PyModule_AddIntConstant(m, "TYPE_I16", RAY_I16);
  PyModule_AddIntConstant(m, "TYPE_I32", RAY_I32);
  PyModule_AddIntConstant(m, "TYPE_I64", RAY_I64);
  PyModule_AddIntConstant(m, "TYPE_F32", RAY_F32);
  PyModule_AddIntConstant(m, "TYPE_F64", RAY_F64);
  PyModule_AddIntConstant(m, "TYPE_DATE", RAY_DATE);
  PyModule_AddIntConstant(m, "TYPE_TIME", RAY_TIME);
  PyModule_AddIntConstant(m, "TYPE_TIMESTAMP", RAY_TIMESTAMP);
  PyModule_AddIntConstant(m, "TYPE_TIMESPAN", RAY_TIMESPAN);
  PyModule_AddIntConstant(m, "TYPE_GUID", RAY_GUID);
  PyModule_AddIntConstant(m, "TYPE_SYMBOL", RAY_SYM);
  PyModule_AddIntConstant(m, "TYPE_STR", RAY_STR);
  PyModule_AddIntConstant(m, "TYPE_TABLE", RAY_TABLE);
  PyModule_AddIntConstant(m, "TYPE_DICT", RAY_DICT);
  PyModule_AddIntConstant(m, "TYPE_LAMBDA", RAY_LAMBDA);
  PyModule_AddIntConstant(m, "TYPE_UNARY", RAY_UNARY);
  PyModule_AddIntConstant(m, "TYPE_BINARY", RAY_BINARY);
  PyModule_AddIntConstant(m, "TYPE_VARY", RAY_VARY);
  PyModule_AddIntConstant(m, "TYPE_NULL", RAY_NULL);
  PyModule_AddIntConstant(m, "TYPE_ERR", RAY_ERROR);

  g_null_obj = (RayObject *)RayObjectType.tp_alloc(&RayObjectType, 0);
  if (g_null_obj == NULL) {
    Py_DECREF(m);
    return NULL;
  }

  g_null_obj->obj = RAY_NULL_OBJ;
  Py_INCREF(g_null_obj);

  if (PyModule_AddObject(m, "NULL_OBJ", (PyObject *)g_null_obj) < 0) {
    Py_DECREF(g_null_obj);
    Py_DECREF(m);
    return NULL;
  }

  return m;
}
