# SLOTS:  `__slots__`

This is an attempt to include the `__slots__` feature in MicroPython with some help from AI. This is just an experiment and may not be useful for anything serious.

This implementation comprises all the files in the 'py' directory.

I just wanted to make it clear that this is not part of the official MicroPython implementation. If you choose to try it, you accept the risk of it not working.

To include the `__slot__` functionalities, you need to build your own firmware.

Bench test runs showed a RAM saving of around 50%. Tested on ESP32, RP2 and UNIX ports.

# Files

```
$ tree .
.
├── examples
│   ├── immutable_config.py
│   ├── protocol_frames.py
│   ├── sensor_readings.py
│   └── slot_descriptors.py
├── py
│   ├── mpconfig.h
│   ├── obj.h
│   ├── objobject.c
│   ├── objtype.c
│   ├── objtype.h
│   └── vm.c
├── README.md
├── session
│   ├── Log.md
│   ├── Notes.md
│   ├── README.md
│   ├── REQ.md
│   └── Tests.md
└── tests
    ├── bench_slots_ram.py
    ├── run_all.py
    ├── test_slots_basic.py
    ├── test_slots_descriptor.py
    ├── test_slots_errors.py
    ├── test_slots_inheritance.py
    └── test_slots_special.py

5 directories, 23 files
```

## Implementation

These files were modified:
- `py/mpconfig.h` (`+6`): added `MICROPY_PY_SLOTS`.
- `py/obj.h` (`+5`): added `MP_TYPE_FLAG_HAS_SLOTS` and `MP_TYPE_FLAG_NO_DICT`.
- `py/objtype.h` (`+13`): added `mp_obj_slot_instance_t` and declared `mp_obj_instance_store_attr_raw()`.
- `py/objtype.c` (`+584 / -69`): implemented slot metadata helpers, `mp_type_member_descriptor`, slot validation, `solid_base` conflict checks, compact/non-compact allocation, `MP_UNARY_OP_SIZEOF`, `mp_obj_instance_load_attr()`, `mp_obj_instance_store_attr()`, `mp_obj_instance_store_attr_raw()`, and `mp_obj_new_type()`.
- `py/objobject.c` (`+26`): routed `object.__setattr__()` and `object.__delattr__()` through `mp_obj_instance_store_attr_raw()`.
- `py/vm.c` (`+5`): restricted `MP_OPT_LOAD_ATTR_FAST_PATH` to instance types without `MP_TYPE_FLAG_HAS_SLOTS`.

## Session log

The files under `session` are just a record of my session with `agy`. This could be useful for anyone who wants to know the details.

However, the files are rather technically dense and not easy to read.

# Build firmwares

## On esp32:
```
#!/bin/bash
# file: mpb_esp32_default.sh
export PATH="$HOME/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

echo "=========================================================="
echo "Setting up for esp32 build"
echo "Using esp-idf-611"
export IDF_PATH="$HOME/H2/ESP-IDF/v611"
echo "MCU type esp32"
export IDF_TARGET="esp32"
source $IDF_PATH/export.sh

# clean-up last build
rm -rf build-ESP32_GENERIC

# ESP32
# make V=1 BOARD=ESP32_KAKI5
make BOARD=ESP32_GENERIC  CFLAGS_EXTRA="-DMICROPY_PY_SLOTS=1 -DMICROPY_PY_SYS_GETSIZEOF=1"

echo "=========================================================="

```

## On rp2:
```
#!/bin/bash
# file: mpb_rp2040.sh

echo "=========================================================="

echo "Setting up for RP2040-Pico board 4MB Flash"
rm -rf build-RPI_PICO
make BOARD=RPI_PICO CFLAGS_EXTRA="-DMICROPY_PY_SLOTS=1 -DMICROPY_PY_SYS_GETSIZEOF=1" submodules all  -j$(nproc)
echo "Build micropython for RP2040-PICO board 4MB completed"
echo "Done!"

```

## On unix:
```
$ cat variants/kaki5/mpconfigvariant.h
// Set base feature level.
#define MICROPY_CONFIG_ROM_LEVEL (MICROPY_CONFIG_ROM_LEVEL_EXTRA_FEATURES)

// Enable extra Unix features.
#include "../mpconfigvariant_common.h"

// Enable __slots__ and sys.getsizeof
#define MICROPY_PY_SLOTS	 (1)
#define MICROPY_PY_SYS_GETSIZEOF (1)

$ make VARIANT=kaki5 -j4

```

# Functionality test results.

## On esp32:
```
$ mpr u0 mount . run run_all.py
Local directory . is mounted at /remote
test_slots_basic: PASS
test_slots_descriptor: PASS
test_slots_inheritance: PASS
test_slots_special: PASS
test_slots_errors: PASS
All __slots__ tests passed.
```

## On rp2:
```
$ mpr a0 mount . run run_all.py
Local directory . is mounted at /remote
test_slots_basic: PASS
test_slots_descriptor: PASS
test_slots_inheritance: PASS
test_slots_special: PASS
test_slots_errors: PASS
All __slots__ tests passed.
```

## On unix:
```
$ /tmp/mpy run_all.py 
test_slots_basic: PASS
test_slots_descriptor: PASS
test_slots_inheritance: PASS
test_slots_special: PASS
test_slots_errors: PASS
All __slots__ tests passed.
```

# Bench test results

## On esp32:
```
$ mpr u0 run bench_slots_ram.py
=== Attribute Count Sweep (200 instances each) ===
Word size: 4 bytes, assumed GC block: 16 bytes
  n |   dict_B   slot_B saved_B |  d_B/obj  s_B/obj exp_d/s |  saved%
--------------------------------------------------------------------------
  0 |     3200     3200       0 |     16.0     16.0   16/16 |    0.0%
  1 |     6400     3168    3232 |     32.0     15.8   32/16 |   50.5%
  2 |     6384     3200    3184 |     31.9     16.0   32/16 |   49.9%
  3 |     9568     3200    6368 |     47.8     16.0   48/16 |   66.6%
  4 |     9600     6400    3200 |     48.0     32.0   48/32 |   33.3%
  5 |    12784     6400    6384 |     63.9     32.0   64/32 |   49.9%
  6 |    12800     6400    6400 |     64.0     32.0   64/32 |   50.0%
  7 |    16000     6400    9600 |     80.0     32.0   80/32 |   60.0%
  8 |    16000     9520    6480 |     80.0     47.6   80/48 |   40.5%
 12 |    22400    12800    9600 |    112.0     64.0  112/64 |   42.9%
 16 |    32000    16000   16000 |    160.0     80.0  160/80 |   50.0%

=== sys.getsizeof() Single Instance (unrounded struct + table) ===
  n |    dict_sz    slot_sz  saved_B
----------------------------------------
  0 |         16          4       12
  1 |         32          8       24
  2 |         32         12       20
  3 |         48         16       32
  4 |         48         20       28
  5 |         64         24       40
  6 |         64         28       36
  7 |         80         32       48
  8 |         80         36       44
 12 |        112         52       60
 16 |        152         68       84

=== Inheritance, Hybrid, and Native-Base Scenarios (200 instances) ===
scenario                           |   dict_B   slot_B  saved_B  saved%
----------------------------------------------------------------------------
2-level slotted (2+1=3)            |     9568     3200     6368   66.6%
3 slots + __dict__ (no dyn attrs)  |     9568     6400     3168   33.1%
sub omits __slots__ (2 inherited)  |     6400     6400        0    0.0%
Exception subclass (2 attrs)       |    15920    12736     3184   20.0%

=== Incremental Attribute Growth Peak (100 instances, 0 -> 6 attrs) ===
Dict bytes after 1..6 attrs: [3200, 3200, 4800, 4800, 6400, 6400]
Slot bytes after 1..6 attrs: [3184, 3184, 3104, 3104, 3104, 3104]

=== One-Time Class Definition Cost & Break-Even (n=3 attrs) ===
Dict class cost:  78.4 bytes
Slot class cost:  176.0 bytes
Class overhead:   97.6 bytes
Saving/instance:  31.8 bytes
Break-even count: 4 instances

bench_slots_ram: PASS
```

## On rp2:
```
$ mpr a0 run bench_slots_ram.py
=== Attribute Count Sweep (200 instances each) ===
Word size: 4 bytes, assumed GC block: 16 bytes
  n |   dict_B   slot_B saved_B |  d_B/obj  s_B/obj exp_d/s |  saved%
--------------------------------------------------------------------------
  0 |     3200     3200       0 |     16.0     16.0   16/16 |    0.0%
  1 |     6400     3200    3200 |     32.0     16.0   32/16 |   50.0%
  2 |     6400     3200    3200 |     32.0     16.0   32/16 |   50.0%
  3 |     9600     3200    6400 |     48.0     16.0   48/16 |   66.7%
  4 |     9600     6400    3200 |     48.0     32.0   48/32 |   33.3%
  5 |    12800     6400    6400 |     64.0     32.0   64/32 |   50.0%
  6 |    12800     6400    6400 |     64.0     32.0   64/32 |   50.0%
  7 |    16000     6400    9600 |     80.0     32.0   80/32 |   60.0%
  8 |    16000     9600    6400 |     80.0     48.0   80/48 |   40.0%
 12 |    22400    12800    9600 |    112.0     64.0  112/64 |   42.9%
 16 |    32000    16000   16000 |    160.0     80.0  160/80 |   50.0%

=== sys.getsizeof() Single Instance (unrounded struct + table) ===
  n |    dict_sz    slot_sz  saved_B
----------------------------------------
  0 |         16          4       12
  1 |         32          8       24
  2 |         32         12       20
  3 |         48         16       32
  4 |         48         20       28
  5 |         64         24       40
  6 |         64         28       36
  7 |         80         32       48
  8 |         80         36       44
 12 |        112         52       60
 16 |        152         68       84

=== Inheritance, Hybrid, and Native-Base Scenarios (200 instances) ===
scenario                           |   dict_B   slot_B  saved_B  saved%
----------------------------------------------------------------------------
2-level slotted (2+1=3)            |     9600     3200     6400   66.7%
3 slots + __dict__ (no dyn attrs)  |     9600     6400     3200   33.3%
sub omits __slots__ (2 inherited)  |     6400     6400        0    0.0%
Exception subclass (2 attrs)       |    16000    12800     3200   20.0%

=== Incremental Attribute Growth Peak (100 instances, 0 -> 6 attrs) ===
Dict bytes after 1..6 attrs: [3200, 3200, 4800, 4800, 6400, 6400]
Slot bytes after 1..6 attrs: [3200, 3200, 3200, 3200, 3200, 3200]

=== One-Time Class Definition Cost & Break-Even (n=3 attrs) ===
Dict class cost:  80.0 bytes
Slot class cost:  176.0 bytes
Class overhead:   96.0 bytes
Saving/instance:  32.0 bytes
Break-even count: 4 instances

bench_slots_ram: PASS
```

## On unix:
```
$ /tmp/mpy bench_slots_ram.py
=== Attribute Count Sweep (200 instances each) ===
Word size: 8 bytes, assumed GC block: 32 bytes
  n |   dict_B   slot_B saved_B |  d_B/obj  s_B/obj exp_d/s |  saved%
--------------------------------------------------------------------------
  0 |     6400     6400       0 |     32.0     32.0   32/32 |    0.0%
  1 |    12800     6400    6400 |     64.0     32.0   64/32 |   50.0%
  2 |    12800     6400    6400 |     64.0     32.0   64/32 |   50.0%
  3 |    19200     6400   12800 |     96.0     32.0   96/32 |   66.7%
  4 |    19200    12800    6400 |     96.0     64.0   96/64 |   33.3%
  5 |    25600    12800   12800 |    128.0     64.0  128/64 |   50.0%
  6 |    25600    12800   12800 |    128.0     64.0  128/64 |   50.0%
  7 |    32000    12800   19200 |    160.0     64.0  160/64 |   60.0%
  8 |    32000    19200   12800 |    160.0     96.0  160/96 |   40.0%
 12 |    44800    25600   19200 |    224.0    128.0 224/128 |   42.9%
 16 |    64000    32000   32000 |    320.0    160.0 320/160 |   50.0%

=== sys.getsizeof() Single Instance (unrounded struct + table) ===
  n |    dict_sz    slot_sz  saved_B
----------------------------------------
  0 |         32          8       24
  1 |         64         16       48
  2 |         64         24       40
  3 |         96         32       64
  4 |         96         40       56
  5 |        128         48       80
  6 |        128         56       72
  7 |        160         64       96
  8 |        160         72       88
 12 |        224        104      120
 16 |        304        136      168

=== Inheritance, Hybrid, and Native-Base Scenarios (200 instances) ===
scenario                           |   dict_B   slot_B  saved_B  saved%
----------------------------------------------------------------------------
2-level slotted (2+1=3)            |    19200     6400    12800   66.7%
3 slots + __dict__ (no dyn attrs)  |    19200    12800     6400   33.3%
sub omits __slots__ (2 inherited)  |    12800    12800        0    0.0%
Exception subclass (2 attrs)       |    32000    25600     6400   20.0%

=== Incremental Attribute Growth Peak (100 instances, 0 -> 6 attrs) ===
Dict bytes after 1..6 attrs: [6400, 6400, 9600, 9600, 12800, 12800]
Slot bytes after 1..6 attrs: [6400, 6400, 6400, 6400, 6400, 6400]

=== One-Time Class Definition Cost & Break-Even (n=3 attrs) ===
Dict class cost:  160.0 bytes
Slot class cost:  320.0 bytes
Class overhead:   160.0 bytes
Saving/instance:  64.0 bytes
Break-even count: 3 instances

bench_slots_ram: PASS
```

# AI assistant
Antigravity CLI 1.6.1
Gemini Helium (XHigh)


