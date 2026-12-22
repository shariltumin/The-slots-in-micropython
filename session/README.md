# `__slots__` Support for MicroPython

This workspace documents, tests, and demonstrates the implementation of Python `__slots__` in MicroPython at `/H2/home/sharil/MP/20261222/micropython`.

## Build & Run Manually

No tests were executed automatically. To run the test suite and examples manually with the compiled Unix binary:

```sh
# Rebuild standard Unix port if needed
make -C /H2/home/sharil/MP/20261222/micropython/ports/unix -j4

# Run all __slots__ tests
MICROPYPATH=/home/sharil/AGY/SLOTS/tests \
  /H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/tests/run_all.py

# Run RAM usage benchmark tests (slotted vs unslotted)
/H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/tests/bench_slots_ram.py

# Run practical examples
/H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/examples/sensor_readings.py
/H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/examples/immutable_config.py
/H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/examples/protocol_frames.py
/H2/home/sharil/MP/20261222/micropython/ports/unix/build-standard/micropython \
  /home/sharil/AGY/SLOTS/examples/slot_descriptors.py
```

To enable `sys.getsizeof()` and `weakref` checks inside `test_slots_special.py` and `sensor_readings.py`:

```sh
make -C /H2/home/sharil/MP/20261222/micropython/ports/unix \
  BUILD=build-slots-full \
  CFLAGS_EXTRA="-DMICROPY_PY_SYS_GETSIZEOF=1 -DMICROPY_PY_WEAKREF=1" -j4
```

To disable `__slots__` completely (default on `MICROPY_CONFIG_ROM_LEVEL_MINIMUM`):

```sh
make -C /H2/home/sharil/MP/20261222/micropython/ports/unix CFLAGS_EXTRA="-DMICROPY_PY_SLOTS=0" -j4
```

---

## Configuration

| Macro | Default | File | Purpose |
|---|---|---|---|
| `MICROPY_PY_SLOTS` | `MICROPY_CONFIG_ROM_LEVEL_AT_LEAST_CORE_FEATURES` | `py/mpconfig.h` | Enables `__slots__`, `mp_obj_slot_instance_t`, `mp_type_member_descriptor`, and slot inheritance checks. Automatically `0` on `minimal` builds. |

No build files (`py.mk`, `py.cmake`) were modified, and `static_qstr_list` in `py/makeqstrdata.py` is unchanged, preserving `.mpy` bytecode compatibility.

---

## Detailed Implementation

### 1. Type Flags (Zero Overhead on `mp_obj_type_t`)

`mp_obj_type_t` keeps its exact struct layout so no ROM bytes are added to built-in or native types. Two unused bits in `mp_obj_type_t.flags` (`py/obj.h`) are assigned:

| Flag | Value | Meaning |
|---|---|---|
| `MP_TYPE_FLAG_HAS_SLOTS` | `0x0800` | Type either forbids `__dict__` (`!has_dict`) or has `total_slots > 0`. Slot metadata is stored after the standard slots in `type->slots[]`. Signals `vm.c` not to take the direct `self->members` fast path. |
| `MP_TYPE_FLAG_NO_DICT` | `0x1000` | Instances of this type have no per-instance `__dict__` (arbitrary attribute stores and `obj.__dict__` fail with `AttributeError`). |

### 2. Slot Metadata in `mp_obj_type_t.slots[]`

For user classes created in `mp_obj_new_type()` (`py/objtype.c`), standard slots occupy indices `0..9` (`make_new` through `locals_dict`), optionally `10` (`parent`), and optionally `11` (`protocol`).

When `MP_TYPE_FLAG_HAS_SLOTS` is set (`!has_dict || total_slots > 0`), `mp_obj_new_type()` appends 1 or 2 trailing words:

```text
meta_idx = 10 + (HAS_SLOT(parent) ? 1 : 0) + (HAS_SLOT(protocol) ? 1 : 0)

slots[meta_idx]     = MP_OBJ_NEW_SMALL_INT((total_slots << 1) | has_native_base)
slots[meta_idx + 1] = solid_base   // only when MICROPY_MULTIPLE_INHERITANCE && total_slots > 0
```

- Packing `total_slots` and `has_native_base` as a tagged MicroPython small int avoids a separate heap allocation and ensures conservative GC never mistakes metadata for a heap pointer.
- `solid_base` points to the class that introduced the deepest slot layout (`o` when `own_slots_len > 0`, otherwise inherited `best_solid_base`).
- Plain classes (and subclasses like `class L(NormalBase): __slots__ = ()` or `class M: __slots__ = ("__dict__",)`) have `has_dict == true` and `total_slots == 0`, so neither flag nor metadata word is added and they keep the fast `vm.c` dictionary path.

### 3. Instance Memory Layouts

```text
Normal instance (mp_obj_instance_t):
+------------+---------------+--------------------+
| base (1w)  | members (3w)  | subobj[0..k-1]     |
+------------+---------------+--------------------+
                               ^ native base (if k=1)

Compact slot-only instance (mp_obj_slot_instance_t, NO_DICT && !has_native_base):
+------------+------------------------------------+
| base (1w)  | slots[0 .. total_slots-1]          |
+------------+------------------------------------+

Slot + dict OR slot + native base instance (mp_obj_instance_t):
+------------+---------------+--------------------+-------------------------+
| base (1w)  | members (3w)  | native subobj (0/1)| slots[0..total_slots-1] |
+------------+---------------+--------------------+-------------------------+
```

- **ABI preservation**: Keeping `mp_obj_instance_t` whenever `has_native_base` is true preserves `offsetof(mp_obj_instance_t, subobj)` for `py/objexcept.c` and precompiled dynamic native `.mpy` modules using `py/dynruntime.h`.
- **GC safety**: All slot entries are explicitly initialized to `MP_OBJ_NULL` (representing unset/unbound) even if `MICROPY_GC_CONSERVATIVE_CLEAR == 0`. Assigned `mp_obj_t` values are scanned normally by the GC.
- **Typical RAM per instance** (assuming `MICROPY_BYTES_PER_GC_BLOCK = 4 * word_size`):

| Instance Type (3 attrs) | 32-bit (16 B blocks) | 64-bit (32 B blocks) |
|---|---|---|
| Normal dict class (`mp_obj_instance_t` + 4-elem table) | 16 B + 32 B = **48 B** (3 blocks) | 32 B + 64 B = **96 B** (3 blocks) |
| Slotted class (`__slots__ = ("a", "b", "c")`) | 4 B + 12 B = **16 B** (1 block) | 8 B + 24 B = **32 B** (1 block) |
| Savings | **67%** | **67%** |

### 4. Truth Table for `__dict__` and Slot Inheritance

| Class Definition | `has_dict` | `total_slots` | `HAS_SLOTS` | `NO_DICT` | Layout |
|---|---|---|---|---|---|
| `class A: pass` | true | 0 | 0 | 0 | `mp_obj_instance_t` |
| `class B: __slots__ = ()` | false | 0 | 1 | 1 | `mp_obj_slot_instance_t` (0 slots) |
| `class C: __slots__ = ("x", "y")` | false | 2 | 1 | 1 | `mp_obj_slot_instance_t` (2 slots) |
| `class D: __slots__ = ("x", "__dict__")` | true | 1 | 1 | 0 | `mp_obj_instance_t` + 1 slot |
| `class E(C): pass` | true | 2 | 1 | 0 | `mp_obj_instance_t` + 2 slots |
| `class F(C): __slots__ = ("z",)` | false | 3 | 1 | 1 | `mp_obj_slot_instance_t` (3 slots) |
| `class G(C): __slots__ = ()` | false | 2 | 1 | 1 | `mp_obj_slot_instance_t` (2 slots) |
| `class H(A): __slots__ = ("x",)` | true | 1 | 1 | 0 | `mp_obj_instance_t` + 1 slot |
| `class I(D): __slots__ = ("z",)` | true | 2 | 1 | 0 | `mp_obj_instance_t` + 2 slots |
| `class J(C): __slots__ = ("__dict__",)` | true | 2 | 1 | 0 | `mp_obj_instance_t` + 2 slots |
| `class K(Exception): __slots__ = ("code",)` | false | 1 | 1 | 1 | `mp_obj_instance_t` (unused `members`, `subobj[0]`=exc, `subobj[1]`=`code`) |
| `class L(A): __slots__ = ()` | true | 0 | 0 | 0 | `mp_obj_instance_t` |
| `class M: __slots__ = ("__dict__",)` | true | 0 | 0 | 0 | `mp_obj_instance_t` |

### 5. `member_descriptor` Type & Lookup Flow

Each declared non-special slot creates an `mp_obj_member_descriptor_t` inserted into the class's `locals_dict` *after* the `ENABLE_SPECIAL_ACCESSORS` scan and *before* `__set_name__` callbacks execute:

- `mp_obj_instance_load_attr()`:
  - If `MP_TYPE_FLAG_HAS_SLOTS` is clear, behaves identically to stock MicroPython.
  - If `MP_TYPE_FLAG_HAS_SLOTS` is set, calls `mp_obj_class_lookup()` first so slot descriptors take precedence over instance `__dict__`.
  - On `mp_type_member_descriptor`, validates ownership and reads `slots[descr->index]`; if `MP_OBJ_NULL`, falls through to `__getattr__` (or raises `AttributeError`).
  - Otherwise, if `!MP_TYPE_FLAG_NO_DICT`, checks `self->members` (clearing `dest[1]` if a class method is shadowed) and handles `obj.__dict__`.
  - Falls through to `property`, custom `__get__` descriptors, regular class attributes/methods, or `__getattr__`.
- `mp_obj_instance_store_attr()`:
  - For classes with `MP_TYPE_FLAG_HAS_SLOTS`, resolves the attribute in the class hierarchy.
  - Defers `mp_type_member_descriptor` past `__setattr__`/`__delattr__` (when `MP_TYPE_FLAG_HAS_SPECIAL_ACCESSORS` is set) so custom hooks intercept slot writes and deletes just like Python 3.
  - Stores into `slots[descr->index]` (or resets to `MP_OBJ_NULL` on delete, returning `false` if already unset so `AttributeError` is raised).
  - If not a `member_descriptor` and `MP_TYPE_FLAG_NO_DICT` is set, returns `false` (`AttributeError`).
- `py/vm.c` (`MP_BC_LOAD_ATTR` fast path):
  - Changed condition to `(type->flags & (MP_TYPE_FLAG_INSTANCE_TYPE | MP_TYPE_FLAG_HAS_SLOTS)) == MP_TYPE_FLAG_INSTANCE_TYPE` so slotted instances never bypass `mp_load_attr()`.

### 6. Validation & Multiple Inheritance

During `mp_obj_new_type()`, all validation runs before mutating base `MP_TYPE_FLAG_IS_SUBCLASSED` flags or inserting descriptors into `locals_dict`:

- A `str` `__slots__` declares one slot (not an iteration of characters).
- Any other object is iterated with `mp_getiter()`/`mp_iternext()` (supporting `tuple`, `list`, `set`, `dict` keys, generators, custom iterables).
- Each item must be `str` and a valid ASCII identifier (`len > 0`, first char `isalpha || '_'`, subsequent chars `unichar_isident`, cast to `byte`).
- Any name already present in `locals_dict` (class variable, method, `property`, `__slots__`, `__new__`, `__module__`, `__qualname__`, `__dict__`) raises `ValueError`.
- `__dict__` in `__slots__` raises `TypeError("__dict__ slot disallowed: we already got one")` if duplicated in the same class or if any instance base already has a `__dict__`.
- Total slots per class are capped at `65535` (`0xffff`), raising `ValueError("too many __slots__")` above that limit.
- Under `MICROPY_MULTIPLE_INHERITANCE`, if two bases have `total_slots > 0` and neither base's `solid_base` is a subclass of the other, `TypeError("multiple bases have instance lay-out conflict")` is raised.

---

## API Reference

### C API (`py/objtype.h`, `py/obj.h`, `py/objtype.c`)

- **`MICROPY_PY_SLOTS`** (`py/mpconfig.h`): compile-time feature macro.
- **`MP_TYPE_FLAG_HAS_SLOTS`** (`0x0800`, `py/obj.h`): type flag indicating slot metadata exists on `type->slots[]`.
- **`MP_TYPE_FLAG_NO_DICT`** (`0x1000`, `py/obj.h`): type flag indicating no per-instance `__dict__`.
- **`mp_obj_slot_instance_t`** (`py/objtype.h`): compact instance struct `{ mp_obj_base_t base; mp_obj_t slots[]; }`.
- **`bool mp_obj_instance_store_attr_raw(mp_obj_t self_in, qstr attr, mp_obj_t value)`** (`py/objtype.h`): bypasses `__setattr__`/`__delattr__`, writing or deleting (`value == MP_OBJ_NULL`) a slot descriptor if present, or falling back to `self->members` unless `MP_TYPE_FLAG_NO_DICT` is set. Returns `false` if the attribute cannot be stored or is missing on delete.
- **`mp_obj_new_instance()`** (`py/objtype.c`): allocates `mp_obj_slot_instance_t` for compact slot-only types or `mp_obj_instance_t` with `num_native_bases + total_slots` trailing words otherwise; initializes all slots to `MP_OBJ_NULL`.
- **`mp_type_member_descriptor`** (`static` in `py/objtype.c`): descriptor type (`'member_descriptor'`) created for each declared slot.

### Python API

- **`class C: __slots__ = ...`**: accepts `str`, `tuple`, `list`, `set`, `dict` (keys), generators, or any iterable of identifier strings.
- **`C.<slot>`** (`member_descriptor`):
  - `repr(C.<slot>)` -> `"<member '<slot>' of '<C>' objects>"`
  - `C.<slot>.__name__` -> `'<slot>'`
  - `C.<slot>.__objclass__` -> `C`
  - `C.<slot>.__get__(instance, owner=None)` -> slot value, descriptor (when `instance is None and owner is not None`), `TypeError` (when both are `None` or `instance` is incompatible), or `AttributeError` (when unset) *(requires `MICROPY_PY_DESCRIPTORS`)*
  - `C.<slot>.__set__(instance, value)` -> sets slot value *(requires `MICROPY_PY_DESCRIPTORS`)*
  - `C.<slot>.__delete__(instance)` -> unsets slot value or raises `AttributeError` if unset *(requires `MICROPY_PY_DESCRIPTORS`)*
- **`object.__setattr__(inst, name, value)` / `object.__delattr__(inst, name)`**: works on slot-only and slot+dict instances, bypassing custom `__setattr__`/`__delattr__` and enforcing `MP_TYPE_FLAG_NO_DICT` *(requires `MICROPY_PY_DELATTR_SETATTR`)*.
- **`sys.getsizeof(inst)`**: returns exact struct byte size (plus `members.table` allocation when non-compact) *(requires `MICROPY_PY_SYS_GETSIZEOF`)*.
- **`type(name, bases, namespace)`**: supports `__slots__` identically to `class` statements.

---

## Limitations & Differences from CPython

1. **ASCII-only slot identifiers**: Slot names are validated with MicroPython's ASCII-only `unichar_isalpha()` / `unichar_isident()`, matching MicroPython's lexer. Non-ASCII identifiers raise `TypeError`.
2. **No private name mangling**: MicroPython does not implement `__private` -> `_Class__private` name mangling (existing `tests/cpydiff/core_class_name_mangling.py`), so `__private` slot names are stored literally.
3. **`__weakref__` slot is a no-op**: MicroPython's `weakref` module already tracks all GC heap objects in an external table (`mp_weakref_map`). Including `'__weakref__'` in `__slots__` is accepted without allocating a slot word (saving RAM), but no descriptor is created and accessing `obj.__weakref__` raises `AttributeError`.
4. **`__dict__` snapshot remains read-only**: Under `MICROPY_CPYTHON_COMPAT`, `obj.__dict__` on classes that allow a dictionary still returns a read-only copy of `self->members` (not a writable dict or a `getset_descriptor` on the class), and does not include slot attributes.
5. **Duplicate slot names deduplicated**: Repeating a regular slot name within the same class's `__slots__` (e.g., `("x", "x")`) succeeds and preserves `cls.__slots__` as written, but allocates only one internal slot word to save RAM. (Duplicate `"__dict__"` still raises `TypeError`.)
6. **Subclasses of variable-sized native types**: Because MicroPython wraps native base objects in `instance->subobj[0]`, non-empty `__slots__` is permitted on subclasses of `Exception`, `list`, `dict`, `int`, `str`, etc. (unlike CPython for `int`/`str`/`tuple`). However, such subclasses keep the full `mp_obj_instance_t` header for `dynruntime.h` ABI compatibility, so `members` memory is still allocated in the instance header even though arbitrary attribute writes are rejected.
7. **`dir(inst)` omits unset slots**: MicroPython's `dir(obj)` probes qstrs via `mp_load_method_protected()`. `dir(cls)` includes all slot names; `dir(inst)` includes only currently set slots unless `__dir__` is overridden.
8. **Slot count cap**: Maximum `65535` (`0xffff`) total slots (inherited + own) per class due to `uint16_t index` in `mp_obj_member_descriptor_t`.
9. **Fixed `locals_dict`**: Like stock `mp_obj_new_type()`, passing a read-only/fixed dict as `locals_dict` to `type()` is unsupported when inserting descriptors.
10. **C-level `property`/descriptor ordering unchanged**: Existing MicroPython behavior where `property` and generic `__set__`/`__delete__` descriptors run before `__setattr__`/`__delattr__` is left unchanged; only `member_descriptor` defers to `__setattr__`/`__delattr__`.
11. **`__slots__` attribute is not consumed from `locals_dict`**: `cls.__slots__` retains the original object supplied at class creation (including an exhausted generator if one was used). Mutating `cls.__slots__` afterward does not alter instance layout.
12. **Member descriptor methods gated by `MICROPY_PY_DESCRIPTORS`**: When `MICROPY_PY_DESCRIPTORS=0`, attribute access (`inst.x`, `inst.x = v`, `del inst.x`) still works directly inside `objtype.c`, but calling `C.x.__get__` / `__set__` / `__delete__` explicitly is unavailable.
13. **Class attribute assignment on `cls` with `NO_DICT`**: Overwriting a slot descriptor on the class (`C.x = 42`) or deleting it (`del C.x`) works and matches CPython; saved descriptor references continue to access slot storage on valid instances.
14. **Existing `core_class_mro` behavior**: MicroPython uses depth-first left-to-right lookup rather than C3 linearization. Slot compatibility checks use `solid_base` subclass relationships.
15. **Testing note**: All C builds listed in `Log.md` compiled cleanly with zero errors/warnings under `-Wall -Werror`, and all test/example scripts are provided unexecuted for manual verification with MicroPython.

---

## Repository Contents

- [`Log.md`](file:///home/sharil/AGY/SLOTS/Log.md) — engineering findings, design notes, fixes, diff stats, and build verification log.
- `tests/` — standalone MicroPython test scripts (`test_slots_basic.py`, `test_slots_descriptor.py`, `test_slots_inheritance.py`, `test_slots_special.py`, `test_slots_errors.py`, `run_all.py`, `bench_slots_ram.py`).
- `examples/` — practical MicroPython examples (`sensor_readings.py`, `immutable_config.py`, `protocol_frames.py`, `slot_descriptors.py`).
