# :material-view-column: Splayed and Parted Tables

In Rayforce-Py, you can set a table splayed to the disk and load it back.

## Setting a Table Splayed

```python
>>> table.set_splayed(path="path/to/directory/")
# Folder and files gets created
```
!!! note ""
    - `path` (str): Path where to store the table. (has to be directory with `/`)
    - `symlink` (str, optional): Path to a shared symbol file (conventionally `<db root>/sym`). Pass the same path for every partition of a parted table.

!!! note ""
    When you set a table splayed, each column is saved as a separate file in the specified directory. The directory will contain
    `.d` file (metadata) and one file per column (named after the column)

    Optionally - a `sym` file gets created as well.

## Loading a Splayed Table
```python
>>> table = Table.from_splayed("path/to/directory/")
>>> table.columns()
Vector([Symbol('category'), Symbol('amount'), Symbol('status')])

>>> result = table.select("*").execute()
>>> result.values()
...
```
!!! warning ""
    Splayed tables require using `.select()` before accessing values. Direct access to `.values()` will raise a `RayforcePartedTableError`.
    Any destructive operation (`update()` `insert()` `upsert()` is forbidden until the table is loaded into memory by using `select()`)

!!! note ""
    - `path` (str): Path to the directory containing the splayed table.
    - `symfile` (str, optional): Path to the shared symbol (`sym`) file written by `set_splayed(..., symlink=...)`.

## Loading a Parted Table

A parted table is a root directory with one sub-directory per partition, each holding a splayed
table with the same name:

```
db/
├── sym                  # optional shared symbol file
├── 2001.01.01/
│   └── prices/          # splayed table "prices"
└── 2001.01.02/
    └── prices/
```

Minimal runnable example:

```python
from datetime import datetime

from rayforce import I32, Table, Timestamp, Vector

day1 = Table.from_dict({
    "timestamp": Vector([datetime(2001, 1, 1, 1, 1, s) for s in (1, 2, 3)], ray_type=Timestamp),
    "price": Vector([1, 2, 3], ray_type=I32),
})
day2 = Table.from_dict({
    "timestamp": Vector([datetime(2001, 1, 2, 1, 1, s) for s in (1, 2, 3)], ray_type=Timestamp),
    "price": Vector([4, 5, 6], ray_type=I32),
})

# Partition directories must be named YYYY.MM.DD (dots, not hyphens)
day1.set_splayed("./db/2001.01.01/prices/", "./db/sym")
day2.set_splayed("./db/2001.01.02/prices/", "./db/sym")

parted = Table.from_parted("./db/", "prices")
print(parted.columns())
# [Symbol('date'), Symbol('timestamp'), Symbol('price')]

print(parted.select("*").execute())  # 6 rows: date, timestamp, price
```

!!! note ""
    - `path` (str): Root directory that contains the partition sub-directories.
    - `name` (str): Name of the splayed table inside each partition directory (`prices` above).

The partition column is prepended to the result and is derived from the directory names:

| Partition directory names | Example | Added column | Type |
|---|---|---|---|
| All dotted dates `YYYY.MM.DD` | `2001.01.01` | `date` | `Date` |
| All integers | `2`, `10` | `part` | `I64` (sorted numerically) |

Like splayed tables, you must use `.select()` before accessing values or running destructive operations.

!!! warning "Hyphenated directories are not partitions"
    Only directories named `YYYY.MM.DD` (for example `2001.01.01`) or plain integers are recognised as
    partitions. This follows the Rayforce date literal format (`2001.01.01`), which is also how `Date`
    values are printed. A directory such as `2001-01-01` is **not** a partition name:

    - If no directory under `path` is a valid partition, `from_parted` raises
      `RayforceUserError: io: parted <path>: no partition directories`.
    - If some directories are valid and others are hyphenated, the hyphenated ones are silently skipped
      and their rows are missing from the result.

    Rename such directories (`2001-01-01` → `2001.01.01`), or build the path with
    `date.strftime("%Y.%m.%d")`.
