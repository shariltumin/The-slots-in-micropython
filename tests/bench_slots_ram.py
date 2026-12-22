# RAM usage benchmark tests comparing __slots__ vs normal dict-backed classes.
# Run manually with MicroPython (do not run with CPython).
#
# Usage:
#   ./micropython tests/bench_slots_ram.py

import gc
import sys

try:
    import struct
    WORD_SIZE = struct.calcsize("P")
except ImportError:
    WORD_SIZE = 0

GC_BLOCK = 4 * WORD_SIZE
COUNT = 200  # Small enough for MCU heaps, large enough to amortize noise

# Matches hash_allocation_sizes[] in py/map.c (100% load factor).
_HASH_SIZES = (0, 2, 4, 6, 8, 10, 12, 17, 23, 29, 37)


def _round_up(nbytes, align):
    return ((nbytes + align - 1) // align) * align


def _dict_table_alloc(n_attrs):
    for sz in _HASH_SIZES:
        if sz >= n_attrs:
            return sz
    return n_attrs


def _expected_dict_bytes(n_attrs):
    alloc = _dict_table_alloc(n_attrs)
    table = _round_up(alloc * 2 * WORD_SIZE, GC_BLOCK) if alloc else 0
    return GC_BLOCK + table


def _expected_slot_bytes(n_attrs):
    return _round_up((1 + n_attrs) * WORD_SIZE, GC_BLOCK)


def _make_attr_names(n):
    return tuple("a%d" % i for i in range(n))


def _make_pair(n_attrs):
    names = _make_attr_names(n_attrs)
    dict_cls = type("Dict%d" % n_attrs, (), {})
    slot_cls = type("Slot%d" % n_attrs, (), {"__slots__": names})
    return dict_cls, slot_cls, names


def _populate_and_measure(cls, names, count, factory=None):
    # Pre-warm qstrs/class paths once before snapshotting gc.mem_alloc().
    warm = factory(cls) if factory else cls()
    for i in range(len(names)):
        setattr(warm, names[i], i)
    del warm

    # Pre-allocate container so list growth is excluded from measurement.
    pool = [None] * count
    n_attrs = len(names)
    gc.collect()
    before = gc.mem_alloc()

    if factory:
        for idx in range(count):
            obj = factory(cls)
            for i in range(n_attrs):
                setattr(obj, names[i], i)
            pool[idx] = obj
    else:
        for idx in range(count):
            obj = cls()
            for i in range(n_attrs):
                setattr(obj, names[i], i)
            pool[idx] = obj

    gc.collect()
    after = gc.mem_alloc()
    sample = pool[0]
    sizeof_val = sys.getsizeof(sample) if hasattr(sys, "getsizeof") else None
    del pool, sample
    gc.collect()
    return after - before, sizeof_val


def _warm_class(cls_name, names, use_slots):
    # Separate frame so the temporary warm-up class is not retained on stack.
    if use_slots:
        type(cls_name, (), {"__slots__": names})
    else:
        type(cls_name, (), {})


def _measure_class_cost(n_attrs, use_slots, n_classes=20):
    names = _make_attr_names(n_attrs)
    cls_name = "CostSlot" if use_slots else "CostDict"
    _warm_class(cls_name, names, use_slots)
    classes = [None] * n_classes
    gc.collect()
    before = gc.mem_alloc()
    if use_slots:
        for i in range(n_classes):
            classes[i] = type(cls_name, (), {"__slots__": names})
    else:
        for i in range(n_classes):
            classes[i] = type(cls_name, (), {})
    gc.collect()
    after = gc.mem_alloc()
    del classes
    gc.collect()
    return (after - before) / n_classes


def _pct_saved(dict_b, slot_b):
    if dict_b == 0:
        return 0.0
    return (dict_b - slot_b) * 100.0 / dict_b


def bench_attribute_sweep():
    print("=== Attribute Count Sweep (%d instances each) ===" % COUNT)
    if WORD_SIZE:
        print("Word size: %d bytes, assumed GC block: %d bytes" % (WORD_SIZE, GC_BLOCK))
    print(
        "%3s | %8s %8s %7s | %8s %8s %7s | %7s"
        % ("n", "dict_B", "slot_B", "saved_B", "d_B/obj", "s_B/obj", "exp_d/s", "saved%")
    )
    print("-" * 74)

    for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16):
        dict_cls, slot_cls, names = _make_pair(n)
        dict_b, dict_sz = _populate_and_measure(dict_cls, names, COUNT)
        slot_b, slot_sz = _populate_and_measure(slot_cls, names, COUNT)
        saved_b = dict_b - slot_b
        d_per = dict_b / COUNT
        s_per = slot_b / COUNT
        pct = _pct_saved(dict_b, slot_b)

        if WORD_SIZE:
            exp = "%d/%d" % (_expected_dict_bytes(n), _expected_slot_bytes(n))
        else:
            exp = "n/a"

        print(
            "%3d | %8d %8d %7d | %8.1f %8.1f %7s | %6.1f%%"
            % (n, dict_b, slot_b, saved_b, d_per, s_per, exp, pct)
        )

        if n == 0:
            assert slot_b <= dict_b, "n=0 slot_b (%d) > dict_b (%d)" % (slot_b, dict_b)
        else:
            assert slot_b < dict_b, "n=%d slot_b (%d) >= dict_b (%d)" % (n, slot_b, dict_b)
            if dict_sz is not None and slot_sz is not None:
                assert slot_sz < dict_sz, "n=%d getsizeof slot (%d) >= dict (%d)" % (
                    n,
                    slot_sz,
                    dict_sz,
                )


def bench_sizeof_comparison():
    if not hasattr(sys, "getsizeof"):
        print("\n=== sys.getsizeof() not enabled in this build (skipped) ===")
        return

    print("\n=== sys.getsizeof() Single Instance (unrounded struct + table) ===")
    print("%3s | %10s %10s %8s" % ("n", "dict_sz", "slot_sz", "saved_B"))
    print("-" * 40)
    for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16):
        dict_cls, slot_cls, names = _make_pair(n)
        d = dict_cls()
        s = slot_cls()
        for i in range(n):
            setattr(d, names[i], i)
            setattr(s, names[i], i)
        dsz = sys.getsizeof(d)
        ssz = sys.getsizeof(s)
        print("%3d | %10d %10d %8d" % (n, dsz, ssz, dsz - ssz))
        assert ssz < dsz, "n=%d getsizeof slot (%d) >= dict (%d)" % (n, ssz, dsz)


def bench_inheritance_and_hybrids():
    print("\n=== Inheritance, Hybrid, and Native-Base Scenarios (%d instances) ===" % COUNT)
    print("%-34s | %8s %8s %8s %7s" % ("scenario", "dict_B", "slot_B", "saved_B", "saved%"))
    print("-" * 76)

    # 1. Two-level slot-only inheritance (2 + 1 = 3 slots -> 1 GC block)
    class DictBase2:
        pass

    class DictSub3(DictBase2):
        pass

    class SlotBase2:
        __slots__ = ("a0", "a1")

    class SlotSub3(SlotBase2):
        __slots__ = ("a2",)

    db, _ = _populate_and_measure(DictSub3, ("a0", "a1", "a2"), COUNT)
    sb, _ = _populate_and_measure(SlotSub3, ("a0", "a1", "a2"), COUNT)
    print("%-34s | %8d %8d %8d %6.1f%%" % ("2-level slotted (2+1=3)", db, sb, db - sb, _pct_saved(db, sb)))
    assert sb < db

    # 2. __slots__ + __dict__ with no dynamic attrs (saves members.table)
    class SlotPlusDict3:
        __slots__ = ("a0", "a1", "a2", "__dict__")

    mb, _ = _populate_and_measure(SlotPlusDict3, ("a0", "a1", "a2"), COUNT)
    print("%-34s | %8d %8d %8d %6.1f%%" % ("3 slots + __dict__ (no dyn attrs)", db, mb, db - mb, _pct_saved(db, mb)))
    assert mb < db

    # 3. Subclass of 2-slot class omitting __slots__ (2 slots + unused dict header)
    class Dict2:
        pass

    class SubNoSlots2(SlotBase2):
        pass

    d2b, _ = _populate_and_measure(Dict2, ("a0", "a1"), COUNT)
    sn2b, _ = _populate_and_measure(SubNoSlots2, ("a0", "a1"), COUNT)
    print("%-34s | %8d %8d %8d %6.1f%%" % ("sub omits __slots__ (2 inherited)", d2b, sn2b, d2b - sn2b, _pct_saved(d2b, sn2b)))
    assert sn2b <= d2b

    # 4. Native base (Exception) with 2 attributes
    class DictExc(Exception):
        pass

    class SlotExc(Exception):
        __slots__ = ("a0", "a1")

    deb, _ = _populate_and_measure(DictExc, ("a0", "a1"), COUNT, factory=lambda c: c("e"))
    seb, _ = _populate_and_measure(SlotExc, ("a0", "a1"), COUNT, factory=lambda c: c("e"))
    print("%-34s | %8d %8d %8d %6.1f%%" % ("Exception subclass (2 attrs)", deb, seb, deb - seb, _pct_saved(deb, seb)))
    assert seb < deb


def bench_incremental_growth():
    print("\n=== Incremental Attribute Growth Peak (100 instances, 0 -> 6 attrs) ===")
    count = 100
    names = _make_attr_names(6)
    dict_cls = type("GrowDict", (), {})
    slot_cls = type("GrowSlot", (), {"__slots__": names})

    for label, cls in (("Dict", dict_cls), ("Slot", slot_cls)):
        warm = cls()
        for i in range(len(names)):
            setattr(warm, names[i], i)
        del warm

        pool = [None] * count
        step_bytes = [0] * len(names)
        gc.collect()
        before = gc.mem_alloc()
        for idx in range(count):
            pool[idx] = cls()
        for k in range(len(names)):
            for idx in range(count):
                setattr(pool[idx], names[k], k)
            gc.collect()
            step_bytes[k] = gc.mem_alloc() - before
        del pool
        gc.collect()
        print("%-4s bytes after 1..6 attrs: %s" % (label, step_bytes))
        del step_bytes


def bench_class_overhead_breakeven():
    print("\n=== One-Time Class Definition Cost & Break-Even (n=3 attrs) ===")
    n = 3
    dict_cls, slot_cls, names = _make_pair(n)
    dict_inst_b, _ = _populate_and_measure(dict_cls, names, COUNT)
    slot_inst_b, _ = _populate_and_measure(slot_cls, names, COUNT)
    save_per_inst = (dict_inst_b - slot_inst_b) / COUNT

    dict_cls_b = _measure_class_cost(n, False)
    slot_cls_b = _measure_class_cost(n, True)
    overhead = slot_cls_b - dict_cls_b

    print("Dict class cost:  %.1f bytes" % dict_cls_b)
    print("Slot class cost:  %.1f bytes" % slot_cls_b)
    print("Class overhead:   %.1f bytes" % overhead)
    print("Saving/instance:  %.1f bytes" % save_per_inst)
    if overhead > 0 and save_per_inst > 0:
        breakeven = int(overhead // save_per_inst) + 1
        print("Break-even count: %d instances" % breakeven)
    else:
        print("Break-even count: 1 instance")


def main():
    bench_attribute_sweep()
    bench_sizeof_comparison()
    bench_inheritance_and_hybrids()
    bench_incremental_growth()
    bench_class_overhead_breakeven()
    print("\nbench_slots_ram: PASS")


main()
