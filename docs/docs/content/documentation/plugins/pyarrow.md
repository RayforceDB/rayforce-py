# :fontawesome-solid-arrow-right-arrow-left: PyArrow Integration

<b>This functionality is in Alpha and may behave unexpectedly</b>

Rayforce-Py converts between `pyarrow.Table` and Rayforce-Py [:octicons-table-24: Tables](../data-types/table/overview.md ) in both directions. Arrow is the in-memory format shared by pandas, polars, DuckDB and Parquet, so this is also a route to and from those tools.

## Installation

PyArrow is an optional dependency, imported only when a conversion function is called. Install it with:

```bash
pip install rayforce-py[parquet]
```

Or install PyArrow directly: `pip install "pyarrow>=10.0.0"`. Without it, `from_arrow()` and `to_arrow()` raise `ImportError`.

## Arrow to Rayforce: `from_arrow`

```python
>>> import pyarrow as pa
>>> from rayforce.plugins.pyarrow import from_arrow

>>> table = from_arrow(pa.table({"id": [1, 2], "name": ["a", "b"]}))
>>> table = from_arrow(arrow_table, strings_as_symbols=True)  # string -> Symbol
```

The type mapping is the one used by [Parquet](parquet.md#type-mapping).

## Rayforce to Arrow: `to_arrow`

### `to_arrow(table: Table, *, timestamp_unit: str = "ns") -> pyarrow.Table`

```python
>>> from rayforce.plugins.pyarrow import to_arrow

>>> arrow_table = to_arrow(table)
>>> df = arrow_table.to_pandas()           # pandas
>>> df = polars.from_arrow(arrow_table)    # polars
```

Column order and names are kept, integer and float widths are kept, and Rayforce nulls become Arrow nulls.

| Rayforce Type | Arrow Type |
|---------------|------------|
| `B8` | `bool` |
| `U8` | `uint8` |
| `I16` | `int16` |
| `I32` | `int32` |
| `I64` | `int64` |
| `F32` | `float32` |
| `F64` | `float64` |
| `String`, `Symbol` | `string` |
| `Date` | `date32` |
| `Time` | `time32[ms]` |
| `Timestamp` | `timestamp[timestamp_unit, tz=UTC]` |

### Limitations

- `String` and `Symbol` both become `string`; use `from_arrow(..., strings_as_symbols=True)` to read them back as symbols.
- Rayforce stores an empty string as a null, so it arrives in Arrow as a null.
- Rayforce timestamps are UTC instants, so the Arrow column has `tz="UTC"` even when the data came from a tz-naive Arrow column.
- `timestamp_unit` is one of `"s"`, `"ms"`, `"us"`, `"ns"`. A conversion that would lose information raises `RayforceConversionError` rather than truncating:
    - a timestamp more precise than `timestamp_unit`;
    - with `"ns"`, a timestamp after 2262-04-11 (Arrow's nanosecond limit; Rayforce reaches 2292). Use `"us"` for those;
    - a `Time` outside `00:00:00.000`–`23:59:59.999`.
- `GUID` columns, generic `List` columns and any other type raise `RayforceConversionError`.
- The data is copied, not shared, and nulls are read one element at a time.
- `from_arrow` widens some types (`int8` to `I16`, `float32` to `F64`, unsigned integers to a wider signed type), so a round trip through Rayforce does not always give back the original Arrow type.
