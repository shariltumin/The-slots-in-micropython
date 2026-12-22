# `__slots__` Implementation Log

## Target Repository

- Source tree: `/H2/home/sharil/MP/20261222/micropython`
- Base commit: `43377f87f` (`tests/ports/esp32/esp32_rmt.py: Fix pin_recv mode and out-loop timing.`)
- Constraints from `REQ.md`: inspect `py/`, implement `__slots__`, write `Log.md`, `README.md`, test scripts, and practical examples; do not run tests with CPython or execute test scripts.

## 1. Findings from Reading MicroPython `py/`

Key files read and findings:

1. **`py/objtype.h` & `py/objtype.c`**
   - User-defined class instances use `mp_obj_instance_t { mp_obj_base_t base; mp_map_t members; mp_obj_t subobj[]; }`.
   - Even an empty instance allocates `mp_obj_base_t` + `mp_map_t` (4 words: 16 B on 32-bit, 32 B on 64-bit). Setting the first attribute allocates a hash table of at least 2 `mp_map_elem_t` entries (another 16 B on 32-bit, 32 B on 64-bit), growing to 4, 6, 8, ... entries.
   - `mp_obj_new_type()` allocates a variable-sized `mp_obj_type_t` via `m_new_obj_var0(mp_obj_type_t, slots, void *, 10 + (bases_len ? 1 : 0) + (base_protocol ? 1 : 0))`.
   - `mp_obj_new_type()` scans `locals_dict` to compute `MP_TYPE_FLAG_HAS_SPECIAL_ACCESSORS` and collect `__set_name__` calls, wraps `__new__` in `staticmethod`, and invokes `__set_name__`.
   - `mp_obj_instance_load_attr()` previously looked in `self->members` first, synthesized a read-only `obj.__dict__` snapshot under `MICROPY_CPYTHON_COMPAT`, then walked bases via `mp_obj_class_lookup()`.
   - `mp_obj_instance_store_attr()` ran `property` and generic `__set__`/`__delete__` checks *before* `__setattr__`/`__delattr__`.
   - `mp_obj_new_type()` previously set `MP_TYPE_FLAG_IS_SUBCLASSED` on base classes during the initial loop, before checking `num_native_bases > 1`.

2. **`py/obj.h`**
   - `mp_obj_type_t` packs `flags` (`uint16_t`) + `name` (`uint16_t`) into 1 word, followed by 12 `uint8_t slot_index_*` bytes (3 words on 32-bit). Adding a 13th `uint8_t` field would add 1 word of padding/alignment to every single ROM type in MicroPython.
   - `flags` used bits `0x0001` through `0x0400`, leaving 5 free bits (`0x0800`–`0x8000`).
   - `MP_OBJ_NULL` is `0` both normally and under `MICROPY_DEBUG_MP_OBJ_SENTINELS` (where `MP_OBJ_STOP_ITERATION` is `4` and `MP_OBJ_SENTINEL` is `8`). Initializing slots explicitly to `MP_OBJ_NULL` avoids relying on `MICROPY_GC_CONSERVATIVE_CLEAR`.

3. **`py/vm.c`**
   - Under `MICROPY_OPT_LOAD_ATTR_FAST_PATH`, `MP_BC_LOAD_ATTR` bypasses `mp_load_attr()` for any type with `MP_TYPE_FLAG_INSTANCE_TYPE` and directly calls `mp_map_lookup(&self->members, ...)`.
   - Without guarding this fast path, compact slotted instances (no `members` field) would crash with memory corruption, and slot+dict subclasses would bypass slot descriptors.

4. **`py/objobject.c`**
   - `object.__setattr__()` and `object.__delattr__()` directly accessed `((mp_obj_instance_t *)self)->members`.
   - Both had to be routed through a shared raw helper so `object.__setattr__(self, name, val)` and `object.__delattr__(self, name)` work on compact slotted instances and enforce `MP_TYPE_FLAG_NO_DICT`.

5. **`py/objexcept.c` & `py/dynruntime.h`**
   - Both access `((mp_obj_instance_t *)self_in)->subobj[0]` directly for native exception and native-base subclasses.
   - Precompiled dynamic native `.mpy` modules depend on `offsetof(mp_obj_instance_t, subobj)`.

6. **`py/modweakref.c` & `py/modbuiltins.c`**
   - `weakref` tracks any GC heap object externally in `MP_STATE_VM(mp_weakref_map)` using `gc_nbytes(ptr) != 0`; it does not require a `__weakref__` slot.
   - `dir(obj)` probes every qstr with `mp_load_method_protected()`.

7. **`py/makeqstrdata.py` & `py/persistentcode.c`**
   - `static_qstr_list` must not be modified to preserve `.mpy` compatibility (`QSTR_LAST_STATIC = MP_QSTR_zip`).
   - All new qstrs (`__slots__`, `__weakref__`, `__objclass__`, `member_descriptor`) are auto-collected from `py/objtype.c`.

8. **`py/unicode.c` / `py/misc.h`**
   - `unichar_isalpha()` and `unichar_isident()` already exist (ASCII-only, matching MicroPython's lexer).
   - Callers must cast `char` to `byte` (unsigned) to prevent negative signed `char` values from bypassing `c < 128`.

## 2. Design Decisions

1. **Feature gate**: Added `MICROPY_PY_SLOTS` in `py/mpconfig.h`, defaulting to `MICROPY_CONFIG_ROM_LEVEL_AT_LEAST_CORE_FEATURES` (enabled on core/basic/extra/full/everything; disabled on minimal builds).
2. **Zero ROM overhead on `mp_obj_type_t`**: Added two flag bits instead of a new `slot_index_*` field:
   - `MP_TYPE_FLAG_HAS_SLOTS (0x0800)`
   - `MP_TYPE_FLAG_NO_DICT (0x1000)`
   Slot metadata is appended directly to `o->slots[]` only for types where `!has_dict || total_slots > 0`:
   - `slots[meta_idx]` = `(const void *)(uintptr_t)MP_OBJ_NEW_SMALL_INT((total_slots << 1) | has_native_base)`
   - `slots[meta_idx + 1]` = `solid_base` (only when `MICROPY_MULTIPLE_INHERITANCE && total_slots > 0`)
   where `meta_idx = 10 + (has_parent ? 1 : 0) + (has_protocol ? 1 : 0)`.
3. **Two instance layouts (preserving `dynruntime.h` ABI)**:
   - Compact `mp_obj_slot_instance_t { mp_obj_base_t base; mp_obj_t slots[]; }` when `(flags & MP_TYPE_FLAG_NO_DICT) && !has_native_base`.
   - Standard `mp_obj_instance_t` with `subobj[num_native_bases + total_slots]` otherwise, keeping `subobj[0]` at the exact ABI offset expected by `py/objexcept.c` and `py/dynruntime.h`.
4. **First-class `member_descriptor` type**:
   - Struct `mp_obj_member_descriptor_t { mp_obj_base_t base; const mp_obj_type_t *owner; qstr name; uint16_t index; }`.
   - Supports `repr()`, `__name__`, `__objclass__`, and (when `MICROPY_PY_DESCRIPTORS` is enabled) `__get__`, `__set__`, and `__delete__`.
   - Validates `inst_type == descr->owner || mp_obj_is_subclass_fast(inst_type, descr->owner)` before reading/writing slot storage.
   - Uses `inst_type` (dynamic type of `self`) rather than `descr->owner` to resolve compact vs non-compact slot base offset, which is essential when mixing a slotted base with a native base via multiple inheritance.
   - Inserted into `locals_dict` *after* the `ENABLE_SPECIAL_ACCESSORS` scan so pure slotted classes do not pay `MP_TYPE_FLAG_HAS_SPECIAL_ACCESSORS` overhead on every attribute access, while still appearing before `__set_name__` runs.
5. **`__setattr__` / `__delattr__` precedence**:
   - In `mp_obj_instance_store_attr()`, `member_descriptor` skips the generic `__set__`/`__delete__` descriptor branch so `__setattr__`/`__delattr__` run first (matching Python 3 and enabling frozen/immutable slotted classes using `object.__setattr__`).
6. **`__dict__` and `__weakref__` handling**:
   - `'__dict__'` sets `has_own_dict = true` without allocating a slot word; rejected with `TypeError` if already declared on the class or inherited from a dictful base, and with `ValueError` if it conflicts with a class variable.
   - `'__weakref__'` is validated for class-variable conflicts and ignored for slot storage since MicroPython's `weakref` module already tracks heap objects externally.
   - Duplicate regular slot names within the same class are deduplicated internally to avoid wasting per-instance RAM while leaving `cls.__slots__` unchanged.
7. **Multiple inheritance (`solid_base`)**:
   - Tracks `solid_base` (the class that introduced the deepest slot layout) and checks subclass compatibility across all slotted bases, raising `TypeError("multiple bases have instance lay-out conflict")` on incompatible layouts.
   - Defers setting `MP_TYPE_FLAG_IS_SUBCLASSED` on bases until after all base, native-base, and `__slots__` validation succeeds.

## 3. Issues Caught During Design & Review

1. **Signed `char` OOB risk**: Casting `str[i]` to `(byte)` before calling `unichar_isalpha()` / `unichar_isident()` prevents negative signed bytes (`>= 0x80`) from passing `c < 128`.
2. **`dest[1]` stale method binding**: When `has_slots && !no_dict` and `self->members` shadows a class method found during the initial `mp_obj_class_lookup()`, clearing `dest[1] = MP_OBJ_NULL` avoids returning a bogus `(value, self)` pair.
3. **`member_descriptor_attr` lookup fallthrough**: Setting `dest[1] = MP_OBJ_SENTINEL` when `attr` is not `__name__` or `__objclass__` ensures `mp_load_method_maybe()` continues into `locals_dict` to find `__get__`, `__set__`, and `__delete__`.
4. **Native-base + slotted mixin offset**: Resolving slot storage from the instance's dynamic type (`self->base.type`) rather than `descr->owner` ensures `class E(Exception, Slotted): __slots__ = ()` accesses `subobj[1]` instead of overlapping `members`.
5. **Test bug caught in static review**: In `tests/test_slots_errors.py`, `type("Bad", (), {"__slots__": ("__module__",)})` does not inject `__module__` or `__qualname__` (only `class` statements do). Replaced those two cases with `class` statement helper functions.
6. **Weakref GC hygiene in test**: In `tests/test_slots_special.py`, moved weakref target creation into `_make_ref()` so the local reference leaves scope before `gc.collect()`.

## 4. Files Modified in MicroPython

`git diff --stat`:
- `py/mpconfig.h` (`+6`): added `MICROPY_PY_SLOTS`.
- `py/obj.h` (`+5`): added `MP_TYPE_FLAG_HAS_SLOTS` and `MP_TYPE_FLAG_NO_DICT`.
- `py/objtype.h` (`+13`): added `mp_obj_slot_instance_t` and declared `mp_obj_instance_store_attr_raw()`.
- `py/objtype.c` (`+584 / -69`): implemented slot metadata helpers, `mp_type_member_descriptor`, slot validation, `solid_base` conflict checks, compact/non-compact allocation, `MP_UNARY_OP_SIZEOF`, `mp_obj_instance_load_attr()`, `mp_obj_instance_store_attr()`, `mp_obj_instance_store_attr_raw()`, and `mp_obj_new_type()`.
- `py/objobject.c` (`+26`): routed `object.__setattr__()` and `object.__delattr__()` through `mp_obj_instance_store_attr_raw()`.
- `py/vm.c` (`+5`): restricted `MP_OPT_LOAD_ATTR_FAST_PATH` to instance types without `MP_TYPE_FLAG_HAS_SLOTS`.

Total: 6 files changed, 639 insertions(+), 69 deletions(-). No build files (`py.mk`, `py.cmake`) required modification.

## 5. Compilation Verification (No Tests Executed)

All builds compiled cleanly with zero errors and zero warnings:

- `make -C ports/unix -j4` (`build-standard/micropython`, `MICROPY_PY_SLOTS=1`): **exit 0**
  - `text=808767  data=72280  bss=3024  dec=884071`
- `make -C ports/unix VARIANT=minimal -j4` (`build-minimal/micropython`, `MICROPY_PY_SLOTS=0`): **exit 0**
  - `text=178229  data=14712  bss=1248  dec=194189`
- `make -C ports/unix VARIANT=minimal BUILD=/tmp/mp-minimal-slots CFLAGS_EXTRA="-DMICROPY_PY_SLOTS=1" -j4`: **exit 0**
  - Verified `MICROPY_PY_SLOTS=1` with `MICROPY_MULTIPLE_INHERITANCE=0`, `MICROPY_PY_DESCRIPTORS=0`, `MICROPY_PY_BUILTINS_PROPERTY=0`, `MICROPY_PY_DELATTR_SETATTR=0`, `MICROPY_CPYTHON_COMPAT=0`, `MICROPY_ERROR_REPORTING=TERSE`.
- `make -C ports/unix VARIANT=standard BUILD=/tmp/mp-std-sizeof CFLAGS_EXTRA="-DMICROPY_PY_SYS_GETSIZEOF=1 -DMICROPY_PY_WEAKREF=1 -DMICROPY_DEBUG_MP_OBJ_SENTINELS=1" -j4`: **exit 0**
  - `text=812407  data=72664  bss=3056  dec=888127`
- Note: `make -C ports/unix VARIANT=coverage -j4` stopped on a pre-existing compiler warning-as-error in `py/mpconfig.h:2557` (`#pragma MPCHECKS mpprint_support_ll` with `-Werror=unknown-pragmas`) while compiling `examples/usercmodule/*`; the partial `build-coverage/` directory was removed.

No MicroPython or CPython test scripts were executed.

## 6. Deliverables Created in `/home/sharil/AGY/SLOTS`

- `Log.md` (this file)
- `README.md`
- `tests/test_slots_basic.py`
- `tests/test_slots_descriptor.py`
- `tests/test_slots_inheritance.py`
- `tests/test_slots_special.py`
- `tests/test_slots_errors.py`
- `tests/run_all.py`
- `examples/sensor_readings.py`
- `examples/immutable_config.py`
- `examples/protocol_frames.py`
- `examples/slot_descriptors.py`
