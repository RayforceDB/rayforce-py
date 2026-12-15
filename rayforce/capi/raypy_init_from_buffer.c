#include "rayforce_c.h"

/* Apply an Arrow validity bitmap (1=valid, 0=null) to `vec` by setting null
 * bits for entries whose bitmap position is zero. Row i of `vec` reads bit
 * `bit_offset + i` (the Arrow array's own offset into a shared bitmap). */
static void apply_null_bitmap(ray_t *vec, const unsigned char *bitmap,
                              Py_ssize_t bit_offset, Py_ssize_t length) {
  for (Py_ssize_t i = 0; i < length; i++) {
    size_t bit = (size_t)(bit_offset + i);
    if (!(bitmap[bit / 8] & (1u << (bit % 8))))
      ray_vec_set_null(vec, i, true);
  }
}

/* Entry `i` of an Arrow offsets buffer: int32 for string/binary, int64
 * (`width` 8) for large_string/large_binary. */
static inline int64_t arrow_offset_at(const void *offsets, int width,
                                      Py_ssize_t i) {
  if (width == 8)
    return ((const int64_t *)offsets)[i];
  return (int64_t)((const int32_t *)offsets)[i];
}

/* Validate the offsets of rows [array_offset, array_offset + length) before
 * any are dereferenced: the offsets buffer must hold length + 1 entries from
 * array_offset, and they must be non-decreasing and within the data buffer.
 * Returns 0, or -1 with ValueError set. */
static int check_arrow_offsets(const Py_buffer *offsets_view,
                               const Py_buffer *data_view, int width,
                               Py_ssize_t array_offset, Py_ssize_t length) {
  if (length == 0)
    return 0;
  size_t needed = ((size_t)array_offset + (size_t)length + 1) * (size_t)width;
  if ((size_t)offsets_view->len < needed) {
    PyErr_SetString(PyExc_ValueError, "Arrow offsets buffer too small");
    return -1;
  }
  int64_t prev = arrow_offset_at(offsets_view->buf, width, array_offset);
  if (prev < 0 || prev > (int64_t)data_view->len) {
    PyErr_SetString(PyExc_ValueError, "Arrow offset out of range");
    return -1;
  }
  for (Py_ssize_t i = 1; i <= length; i++) {
    int64_t cur = arrow_offset_at(offsets_view->buf, width, array_offset + i);
    if (cur < prev || cur > (int64_t)data_view->len) {
      PyErr_SetString(PyExc_ValueError, "Arrow offset out of range");
      return -1;
    }
    prev = cur;
  }
  return 0;
}

/* Pull Arrow's (null_bitmap, offsets, data) trio of buffers from a PyArrow
 * Array's `buffers()` sequence. On success returns 0 with `null_bitmap_py`
 * owned by the caller (may be Py_None) and the two Py_buffers populated.
 * On failure returns -1 with PyErr set and nothing to clean up. */
static int acquire_arrow_string_buffers(PyObject *buffers,
                                        PyObject **null_bitmap_py,
                                        Py_buffer *offsets_view,
                                        Py_buffer *data_view) {
  PyObject *offsets_py = PySequence_GetItem(buffers, 1);
  PyObject *data_py = PySequence_GetItem(buffers, 2);
  *null_bitmap_py = PySequence_GetItem(buffers, 0);
  if (offsets_py == NULL || data_py == NULL) {
    Py_XDECREF(*null_bitmap_py);
    Py_XDECREF(offsets_py);
    Py_XDECREF(data_py);
    return -1;
  }
  if (PyObject_GetBuffer(offsets_py, offsets_view, PyBUF_SIMPLE) < 0) {
    Py_DECREF(offsets_py);
    Py_DECREF(data_py);
    Py_XDECREF(*null_bitmap_py);
    return -1;
  }
  Py_DECREF(offsets_py);
  if (PyObject_GetBuffer(data_py, data_view, PyBUF_SIMPLE) < 0) {
    PyBuffer_Release(offsets_view);
    Py_DECREF(data_py);
    Py_XDECREF(*null_bitmap_py);
    return -1;
  }
  Py_DECREF(data_py);
  return 0;
}

/* Pull Arrow's (null_bitmap, data) pair from a PyArrow Array's `buffers()`
 * sequence — fixed-width numeric/boolean form. Mirrors
 * acquire_arrow_string_buffers; same ownership contract. */
static int acquire_arrow_data_buffer(PyObject *buffers,
                                     PyObject **null_bitmap_py,
                                     Py_buffer *data_view) {
  PyObject *data_py = PySequence_GetItem(buffers, 1);
  *null_bitmap_py = PySequence_GetItem(buffers, 0);
  if (data_py == NULL) {
    Py_XDECREF(*null_bitmap_py);
    return -1;
  }
  if (PyObject_GetBuffer(data_py, data_view, PyBUF_SIMPLE) < 0) {
    Py_DECREF(data_py);
    Py_XDECREF(*null_bitmap_py);
    return -1;
  }
  Py_DECREF(data_py);
  return 0;
}

/* Apply an optional Arrow validity bitmap held in a PyObject. No-op if py
 * is NULL or Py_None. Returns 0, or -1 with ValueError set if the bitmap is
 * too short for bits [bit_offset, bit_offset + length). */
static int apply_optional_null_bitmap_py(ray_t *vec, PyObject *py,
                                         Py_ssize_t bit_offset,
                                         Py_ssize_t length) {
  if (py == NULL || py == Py_None)
    return 0;
  Py_buffer view;
  if (PyObject_GetBuffer(py, &view, PyBUF_SIMPLE) < 0) {
    PyErr_Clear();
    return 0;
  }
  if ((size_t)view.len < ((size_t)bit_offset + (size_t)length + 7) / 8) {
    PyBuffer_Release(&view);
    PyErr_SetString(PyExc_ValueError, "Arrow validity bitmap too small");
    return -1;
  }
  apply_null_bitmap(vec, (const unsigned char *)view.buf, bit_offset, length);
  PyBuffer_Release(&view);
  return 0;
}

/* The Arrow array's `offset` attribute: the first row's position in its
 * (possibly shared) buffers. 0 if the object has none. Returns -1 with
 * PyErr set on a bad value. */
static Py_ssize_t arrow_array_offset(PyObject *arrow_array_obj) {
  PyObject *offset_py = PyObject_GetAttrString(arrow_array_obj, "offset");
  if (offset_py == NULL) {
    PyErr_Clear();
    return 0;
  }
  Py_ssize_t offset = PyLong_AsSsize_t(offset_py);
  Py_DECREF(offset_py);
  if (offset == -1 && PyErr_Occurred())
    return -1;
  if (offset < 0) {
    PyErr_SetString(PyExc_ValueError, "Arrow array offset must be >= 0");
    return -1;
  }
  return offset;
}

// Bulk memcpy from raw buffer (numpy arrays, bytes, etc.)
PyObject *raypy_init_vector_from_raw_buffer(PyObject *self, PyObject *args) {
  (void)self;
  CHECK_MAIN_THREAD();

  int type_code;
  Py_ssize_t length;
  PyObject *buffer_obj;

  if (!PyArg_ParseTuple(args, "inO", &type_code, &length, &buffer_obj))
    return NULL;

  if (length < 0) {
    PyErr_SetString(PyExc_ValueError, "length must be non-negative");
    return NULL;
  }

  int vector_type_code = ray_abs_type(type_code);

  if (length == 0) {
    ray_t *ray_obj = ray_vec_new((int8_t)vector_type_code, 0);
    if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
      if (ray_obj)
        ray_release(ray_obj);
      PyErr_SetString(PyExc_RuntimeError, "Failed to create empty vector");
      return NULL;
    }
    return raypy_wrap_ray_object(ray_obj);
  }

  Py_buffer buffer_view;
  if (PyObject_GetBuffer(buffer_obj, &buffer_view, PyBUF_SIMPLE) < 0) {
    return NULL;
  }

  size_t element_size = ray_scalar_elem_size((int8_t)vector_type_code);
  if (element_size == 0 || vector_type_code == RAY_GUID) {
    PyBuffer_Release(&buffer_view);
    PyErr_SetString(PyExc_ValueError,
                    "Unsupported type code for raw buffer init");
    return NULL;
  }

  size_t expected_size = (size_t)length * element_size;
  if ((size_t)buffer_view.len < expected_size) {
    PyBuffer_Release(&buffer_view);
    PyErr_SetString(PyExc_ValueError, "Buffer too small for given length");
    return NULL;
  }

  ray_t *ray_obj = ray_vec_new((int8_t)vector_type_code, (int64_t)length);
  if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
    if (ray_obj)
      ray_release(ray_obj);
    PyBuffer_Release(&buffer_view);
    PyErr_SetString(PyExc_RuntimeError, "Failed to create vector");
    return NULL;
  }

  memcpy(ray_data(ray_obj), buffer_view.buf, expected_size);
  ray_obj->len = length;

  PyBuffer_Release(&buffer_view);
  return raypy_wrap_ray_object(ray_obj);
}

// Zero-copy API for Arrow buffers.
// init_vector_from_arrow_array(type_code, arrow_array, offset_width=4):
// for string/symbol targets `offset_width` is the byte width of the Arrow
// offsets (4 for string/binary, 8 for large_string/large_binary), and the
// array's own `offset` (a slice) is honoured. Malformed offsets raise
// ValueError instead of reading out of bounds.
PyObject *raypy_init_vector_from_arrow_array(PyObject *self, PyObject *args) {
  (void)self;
  CHECK_MAIN_THREAD();

  int type_code;
  PyObject *arrow_array_obj;
  int offset_width = 4;

  if (!PyArg_ParseTuple(args, "iO|i", &type_code, &arrow_array_obj,
                        &offset_width))
    return NULL;

  if (offset_width != 4 && offset_width != 8) {
    PyErr_SetString(PyExc_ValueError, "offset_width must be 4 or 8");
    return NULL;
  }

  int vector_type_code = ray_abs_type(type_code);

  // Get buffers() method from PyArrow Array
  PyObject *buffers_method = PyObject_GetAttrString(arrow_array_obj, "buffers");
  if (buffers_method == NULL) {
    PyErr_SetString(PyExc_TypeError,
                    "Arrow array object must have buffers() method");
    return NULL;
  }

  PyObject *buffers = PyObject_CallObject(buffers_method, NULL);
  Py_DECREF(buffers_method);
  if (buffers == NULL) {
    return NULL;
  }

  Py_ssize_t num_buffers = PySequence_Size(buffers);
  if (!PySequence_Check(buffers) || num_buffers < 2) {
    Py_DECREF(buffers);
    PyErr_SetString(
        PyExc_ValueError,
        "Arrow array must have at least 2 buffers (null bitmap and data)");
    return NULL;
  }

  if (vector_type_code == RAY_SYM) {
    if (num_buffers < 3) {
      Py_DECREF(buffers);
      PyErr_SetString(PyExc_ValueError, "Invalid Arrow string buffer");
      return NULL;
    }
    Py_ssize_t length = PyObject_Length(arrow_array_obj);
    if (length < 0) {
      Py_DECREF(buffers);
      return NULL;
    }
    Py_ssize_t array_offset = arrow_array_offset(arrow_array_obj);
    if (array_offset < 0) {
      Py_DECREF(buffers);
      return NULL;
    }

    PyObject *null_bitmap_py;
    Py_buffer offsets_view, data_view;
    int rc = acquire_arrow_string_buffers(buffers, &null_bitmap_py,
                                          &offsets_view, &data_view);
    Py_DECREF(buffers);
    if (rc < 0)
      return NULL;
    if (check_arrow_offsets(&offsets_view, &data_view, offset_width,
                            array_offset, length) < 0) {
      PyBuffer_Release(&offsets_view);
      PyBuffer_Release(&data_view);
      Py_XDECREF(null_bitmap_py);
      return NULL;
    }

    const void *offsets = offsets_view.buf;
    const char *data = (const char *)data_view.buf;
    ray_t *ray_obj = ray_sym_vec_new(RAY_SYM_W64, (int64_t)length);
    if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
      if (ray_obj)
        ray_release(ray_obj);
      PyBuffer_Release(&offsets_view);
      PyBuffer_Release(&data_view);
      Py_XDECREF(null_bitmap_py);
      PyErr_SetString(PyExc_RuntimeError, "Failed to create vector");
      return NULL;
    }

    int64_t *ids = (int64_t *)ray_data(ray_obj);
    for (Py_ssize_t i = 0; i < length; i++) {
      int64_t start = arrow_offset_at(offsets, offset_width, array_offset + i);
      int64_t end =
          arrow_offset_at(offsets, offset_width, array_offset + i + 1);
      int64_t id = ray_sym_intern(data + start, (size_t)(end - start));
      if (id < 0) {
        ray_release(ray_obj);
        PyBuffer_Release(&offsets_view);
        PyBuffer_Release(&data_view);
        Py_XDECREF(null_bitmap_py);
        PyErr_SetString(PyExc_RuntimeError,
                        "Failed to intern symbol from arrow data");
        return NULL;
      }
      ids[i] = id;
    }
    ray_obj->len = length;

    rc = apply_optional_null_bitmap_py(ray_obj, null_bitmap_py, array_offset,
                                       length);
    PyBuffer_Release(&offsets_view);
    PyBuffer_Release(&data_view);
    Py_XDECREF(null_bitmap_py);
    if (rc < 0) {
      ray_release(ray_obj);
      return NULL;
    }
    return raypy_wrap_ray_object(ray_obj);
  }

  if (vector_type_code == RAY_STR) {
    if (num_buffers < 3) {
      Py_DECREF(buffers);
      PyErr_SetString(PyExc_ValueError, "Invalid Arrow string buffer");
      return NULL;
    }
    Py_ssize_t length = PyObject_Length(arrow_array_obj);
    if (length < 0) {
      Py_DECREF(buffers);
      return NULL;
    }
    Py_ssize_t array_offset = arrow_array_offset(arrow_array_obj);
    if (array_offset < 0) {
      Py_DECREF(buffers);
      return NULL;
    }

    PyObject *null_bitmap_py;
    Py_buffer offsets_view, data_view;
    int rc = acquire_arrow_string_buffers(buffers, &null_bitmap_py,
                                          &offsets_view, &data_view);
    Py_DECREF(buffers);
    if (rc < 0)
      return NULL;
    if (check_arrow_offsets(&offsets_view, &data_view, offset_width,
                            array_offset, length) < 0) {
      PyBuffer_Release(&offsets_view);
      PyBuffer_Release(&data_view);
      Py_XDECREF(null_bitmap_py);
      return NULL;
    }

    const void *offsets = offsets_view.buf;
    const char *data = (const char *)data_view.buf;
    ray_t *ray_obj = ray_vec_new(RAY_STR, (int64_t)length);
    if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
      if (ray_obj)
        ray_release(ray_obj);
      PyBuffer_Release(&offsets_view);
      PyBuffer_Release(&data_view);
      Py_XDECREF(null_bitmap_py);
      PyErr_SetString(PyExc_RuntimeError, "Failed to create string vector");
      return NULL;
    }

    for (Py_ssize_t i = 0; i < length; i++) {
      int64_t start = arrow_offset_at(offsets, offset_width, array_offset + i);
      int64_t end =
          arrow_offset_at(offsets, offset_width, array_offset + i + 1);
      ray_obj =
          ray_str_vec_append(ray_obj, data + start, (size_t)(end - start));
      if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
        if (ray_obj)
          ray_release(ray_obj);
        PyBuffer_Release(&offsets_view);
        PyBuffer_Release(&data_view);
        Py_XDECREF(null_bitmap_py);
        PyErr_SetString(PyExc_RuntimeError, "Failed to append string");
        return NULL;
      }
    }

    rc = apply_optional_null_bitmap_py(ray_obj, null_bitmap_py, array_offset,
                                       length);
    PyBuffer_Release(&offsets_view);
    PyBuffer_Release(&data_view);
    Py_XDECREF(null_bitmap_py);
    if (rc < 0) {
      ray_release(ray_obj);
      return NULL;
    }
    return raypy_wrap_ray_object(ray_obj);
  }

  Py_ssize_t length = PyObject_Length(arrow_array_obj);
  if (length < 0) {
    Py_DECREF(buffers);
    return NULL;
  }

  PyObject *null_bitmap_py;
  Py_buffer data_view;
  int rc = acquire_arrow_data_buffer(buffers, &null_bitmap_py, &data_view);
  Py_DECREF(buffers);
  if (rc < 0)
    return NULL;

  size_t element_size = ray_scalar_elem_size((int8_t)vector_type_code);
  if (element_size == 0 || vector_type_code == RAY_GUID) {
    PyBuffer_Release(&data_view);
    Py_XDECREF(null_bitmap_py);
    PyErr_SetString(PyExc_ValueError,
                    "Unsupported type code for Arrow array conversion");
    return NULL;
  }

  int is_boolean_bitmap = (vector_type_code == RAY_BOOL);
  size_t expected_size = is_boolean_bitmap ? ((size_t)length + 7) / 8
                                           : (size_t)length * element_size;

  if ((size_t)data_view.len < expected_size) {
    PyBuffer_Release(&data_view);
    Py_XDECREF(null_bitmap_py);
    PyErr_SetString(PyExc_ValueError, "Arrow data buffer too small");
    return NULL;
  }

  ray_t *ray_obj = ray_vec_new((int8_t)vector_type_code, (int64_t)length);
  if (ray_obj == NULL || RAY_IS_ERR(ray_obj)) {
    if (ray_obj)
      ray_release(ray_obj);
    PyBuffer_Release(&data_view);
    Py_XDECREF(null_bitmap_py);
    PyErr_SetString(PyExc_RuntimeError, "Failed to create vector");
    return NULL;
  }

  if (is_boolean_bitmap) {
    const unsigned char *bitmap = (const unsigned char *)data_view.buf;
    unsigned char *bytes = (unsigned char *)ray_data(ray_obj);
    for (Py_ssize_t i = 0; i < length; i++)
      bytes[i] = (bitmap[(size_t)i / 8] >> ((size_t)i % 8)) & 1u;
  } else {
    memcpy(ray_data(ray_obj), data_view.buf, expected_size);
  }
  ray_obj->len = length;

  rc = apply_optional_null_bitmap_py(ray_obj, null_bitmap_py, 0, length);
  PyBuffer_Release(&data_view);
  Py_XDECREF(null_bitmap_py);
  if (rc < 0) {
    ray_release(ray_obj);
    return NULL;
  }
  return raypy_wrap_ray_object(ray_obj);
}
