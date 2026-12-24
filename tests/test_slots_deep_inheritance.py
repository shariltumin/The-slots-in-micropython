# Tests for 4-level deep __slots__ inheritance in MicroPython.
# Run manually with MicroPython (do not run with CPython).

import gc
import sys


def assert_raises(exc_type, fn, *args):
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


# 1. Pure 4-level slotted chain (L1 -> L2 -> L3 -> L4) with asymmetric slot counts
class L1:
    __slots__ = ("a", "b")

    def __init__(self, a, b):
        self.a = a
        self.b = b

    def chain(self):
        return [self.a, self.b]


class L2(L1):
    __slots__ = ("c",)

    def __init__(self, a, b, c):
        super().__init__(a, b)
        self.c = c

    def chain(self):
        res = super().chain()
        res.append(self.c)
        return res


class L3(L2):
    __slots__ = ("d", "e", "f")

    def __init__(self, a, b, c, d, e, f):
        super().__init__(a, b, c)
        self.d = d
        self.e = e
        self.f = f

    def chain(self):
        res = super().chain()
        res.extend((self.d, self.e, self.f))
        return res


class L4(L3):
    __slots__ = ("g", "h")

    def __init__(self, a, b, c, d, e, f, g, h):
        super().__init__(a, b, c, d, e, f)
        self.g = g
        self.h = h

    def chain(self):
        res = super().chain()
        res.extend((self.g, self.h))
        return res


obj = L4(1, 2, 3, 4, 5, 6, 7, 8)
assert obj.chain() == [1, 2, 3, 4, 5, 6, 7, 8]
assert (obj.a, obj.b, obj.c, obj.d, obj.e, obj.f, obj.g, obj.h) == (
    1, 2, 3, 4, 5, 6, 7, 8
)
assert not hasattr(obj, "__dict__")
assert_raises(AttributeError, lambda: obj.__dict__)
assert_raises(AttributeError, lambda: setattr(obj, "extra", 9))
assert_raises(AttributeError, lambda: setattr(obj, "__dict__", {}))
assert_raises(AttributeError, lambda: delattr(obj, "extra"))

# Overwrite each level independently and verify no slot aliasing
for name, val in (
    ("a", 10), ("b", 20), ("c", 30), ("d", 40),
    ("e", 50), ("f", 60), ("g", 70), ("h", 80),
):
    setattr(obj, name, val)
assert obj.chain() == [10, 20, 30, 40, 50, 60, 70, 80]

# Delete and re-assign slots at every level without affecting neighbors
for name, restore in (
    ("a", 100), ("c", 300), ("e", 500), ("h", 800),
):
    delattr(obj, name)
    assert not hasattr(obj, name)
    assert getattr(obj, name, "unset") == "unset"
    assert_raises(AttributeError, getattr, obj, name)
    assert_raises(AttributeError, delattr, obj, name)
    setattr(obj, name, restore)
    assert getattr(obj, name) == restore

assert obj.chain() == [100, 20, 300, 40, 500, 60, 70, 800]

# Separate instances across all 4 levels keep independent storage and layout
i1 = L1("a1", "b1")
i2 = L2("a2", "b2", "c2")
i3 = L3("a3", "b3", "c3", "d3", "e3", "f3")
i4_a = L4(11, 12, 13, 14, 15, 16, 17, 18)
i4_b = L4(21, 22, 23, 24, 25, 26, 27, 28)
i4_a.a = 99
i4_a.g = 88
assert i1.chain() == ["a1", "b1"]
assert i2.chain() == ["a2", "b2", "c2"]
assert i3.chain() == ["a3", "b3", "c3", "d3", "e3", "f3"]
assert i4_a.chain() == [99, 12, 13, 14, 15, 16, 88, 18]
assert i4_b.chain() == [21, 22, 23, 24, 25, 26, 27, 28]
assert_raises(AttributeError, lambda: setattr(i1, "c", 1))
assert_raises(AttributeError, lambda: setattr(i2, "d", 1))
assert_raises(AttributeError, lambda: setattr(i3, "g", 1))

# dir() exposes inherited slots from all 4 levels
cls_dir = dir(L4)
inst_dir = dir(i4_b)
for name in ("a", "b", "c", "d", "e", "f", "g", "h"):
    assert name in cls_dir
    assert name in inst_dir

# GC traces references stored in slots at all 4 levels
gc_obj = L4([1], {"k": 2}, (3, 4), [5, 6], {7}, ["eight"], {"nine": 9}, [10])
gc.collect()
assert gc_obj.chain() == [
    [1], {"k": 2}, (3, 4), [5, 6], {7}, ["eight"], {"nine": 9}, [10]
]


# 2. Member descriptors and object.__setattr__/__delattr__ across 4 levels
assert L1.a.__objclass__ is L1 and L1.a.__name__ == "a"
assert L2.c.__objclass__ is L2 and L2.c.__name__ == "c"
assert L3.d.__objclass__ is L3 and L3.d.__name__ == "d"
assert L4.h.__objclass__ is L4 and L4.h.__name__ == "h"

d_inst = L4(1, 2, 3, 4, 5, 6, 7, 8)
L1.a.__set__(d_inst, 101)
L2.c.__set__(d_inst, 303)
L3.d.__set__(d_inst, 404)
L4.h.__set__(d_inst, 808)
assert L1.a.__get__(d_inst, L4) == 101
assert L2.c.__get__(d_inst, L4) == 303
assert L3.d.__get__(d_inst, L4) == 404
assert L4.h.__get__(d_inst, L4) == 808

# Deeper descriptors must reject shallower ancestor instances
assert_raises(TypeError, L2.c.__get__, i1, L1)
assert_raises(TypeError, L3.d.__set__, i2, 0)
assert_raises(TypeError, L4.h.__delete__, i3)

object.__setattr__(d_inst, "b", 202)
object.__setattr__(d_inst, "g", 707)
assert d_inst.b == 202 and d_inst.g == 707
assert_raises(AttributeError, object.__setattr__, d_inst, "nope", 1)
object.__delattr__(d_inst, "b")
object.__delattr__(d_inst, "g")
assert not hasattr(d_inst, "b") and not hasattr(d_inst, "g")
assert_raises(AttributeError, object.__delattr__, d_inst, "nope")


# 3. Empty __slots__ gaps across 4 levels stay dictless
class Gap1:
    __slots__ = ("r",)


class Gap2(Gap1):
    __slots__ = ()


class Gap3(Gap2):
    __slots__ = ("m1", "m2")


class Gap4(Gap3):
    __slots__ = ()


g = Gap4()
g.r = "root"
g.m1 = "mid1"
g.m2 = "mid2"
assert (g.r, g.m1, g.m2) == ("root", "mid1", "mid2")
assert not hasattr(g, "__dict__")
assert_raises(AttributeError, lambda: setattr(g, "bad", 1))


class LeafOnly1:
    __slots__ = ()


class LeafOnly2(LeafOnly1):
    __slots__ = ()


class LeafOnly3(LeafOnly2):
    __slots__ = ()


class LeafOnly4(LeafOnly3):
    __slots__ = ("leaf",)


lo = LeafOnly4()
lo.leaf = 42
assert lo.leaf == 42
assert not hasattr(lo, "__dict__")
assert_raises(AttributeError, lambda: setattr(lo, "other", 1))


# 4. __dict__ introduced at different depths in a 4-level chain
# 4a. No __slots__ at L3 adds __dict__; L4 stays dictful with its own slot
class DictMid1:
    __slots__ = ("s1",)


class DictMid2(DictMid1):
    __slots__ = ("s2",)


class DictMid3(DictMid2):
    pass


class DictMid4(DictMid3):
    __slots__ = ("s4",)


dm = DictMid4()
dm.s1 = 1
dm.s2 = 2
dm.s4 = 4
dm.dyn = 99
assert (dm.s1, dm.s2, dm.s4, dm.dyn) == (1, 2, 4, 99)
assert dm.__dict__ == {"dyn": 99}
assert "s1" not in dm.__dict__
assert "s2" not in dm.__dict__
assert "s4" not in dm.__dict__


# 4b. Explicit __dict__ slot at L2 propagated through L3 and L4
class ExpDict1:
    __slots__ = ("s1",)


class ExpDict2(ExpDict1):
    __slots__ = ("s2", "__dict__")


class ExpDict3(ExpDict2):
    __slots__ = ("s3",)


class ExpDict4(ExpDict3):
    __slots__ = ("s4",)


ed = ExpDict4()
ed.s1 = 10
ed.s2 = 20
ed.s3 = 30
ed.s4 = 40
ed.extra = "yes"
assert (ed.s1, ed.s2, ed.s3, ed.s4, ed.extra) == (10, 20, 30, 40, "yes")
assert ed.__dict__ == {"extra": "yes"}


# 4c. Normal dictful root followed by 3 slotted levels
class Normal1:
    pass


class Normal2(Normal1):
    __slots__ = ("s2",)


class Normal3(Normal2):
    __slots__ = ("s3",)


class Normal4(Normal3):
    __slots__ = ("s4",)


nm = Normal4()
nm.s2 = 2
nm.s3 = 3
nm.s4 = 4
nm.dyn = 5
assert (nm.s2, nm.s3, nm.s4, nm.dyn) == (2, 3, 4, 5)
assert nm.__dict__ == {"dyn": 5}


# 5. Redeclaring the same slot name at L1, L3, and L4 allocates distinct slots
class Re1:
    __slots__ = ("x", "only1")


class Re2(Re1):
    __slots__ = ("only2",)


class Re3(Re2):
    __slots__ = ("x",)


class Re4(Re3):
    __slots__ = ("x", "only4")


re_obj = Re4()
re_obj.only1 = "one"
re_obj.only2 = "two"
re_obj.only4 = "four"
Re1.x.__set__(re_obj, "x1")
Re3.x.__set__(re_obj, "x3")
re_obj.x = "x4"

assert (re_obj.only1, re_obj.only2, re_obj.only4) == ("one", "two", "four")
assert re_obj.x == "x4"
assert Re1.x.__get__(re_obj, Re4) == "x1"
assert Re3.x.__get__(re_obj, Re4) == "x3"
assert Re4.x.__get__(re_obj, Re4) == "x4"

# Deleting L4's shadowed slot must not remove L1/L3 storage or fall through
del re_obj.x
assert_raises(AttributeError, lambda: re_obj.x)
assert Re1.x.__get__(re_obj, Re4) == "x1"
assert Re3.x.__get__(re_obj, Re4) == "x3"


# 6. Class variable at L3 shadowing slot declared at L1
class Sh1:
    __slots__ = ("v",)


class Sh2(Sh1):
    __slots__ = ()


class Sh3(Sh2):
    __slots__ = ()
    v = "shadowed"


class Sh4(Sh3):
    __slots__ = ("leaf",)


sh = Sh4()
sh.leaf = 7
assert sh.v == "shadowed" and sh.leaf == 7
assert_raises(AttributeError, lambda: setattr(sh, "v", "blocked"))
Sh1.v.__set__(sh, 999)
assert sh.v == "shadowed"
assert Sh1.v.__get__(sh, Sh4) == 999


# 7. 4-level native base chain (Exception -> Err2 -> Err3 -> Err4)
class Err2(Exception):
    __slots__ = ("code",)

    def __init__(self, msg, code):
        self.code = code
        super().__init__(msg)


class Err3(Err2):
    __slots__ = ()


class Err4(Err3):
    __slots__ = ("detail",)

    def __init__(self, msg, code, detail):
        super().__init__(msg, code)
        self.detail = detail


try:
    raise Err4("timeout", 110, "i2c")
except Err4 as exc:
    assert exc.args == ("timeout",)
    assert exc.code == 110
    assert exc.detail == "i2c"
    assert not hasattr(exc, "__dict__")
    assert_raises(AttributeError, lambda: setattr(exc, "extra", 1))


# 8. 4-level diamond inheritance sharing a single solid_base
class Dia1:
    __slots__ = ("root",)


class Dia2L(Dia1):
    __slots__ = ("left",)


class Dia2R(Dia1):
    __slots__ = ()


class Dia3(Dia2L, Dia2R):
    __slots__ = ("mid",)


class Dia4(Dia3):
    __slots__ = ("leaf",)


dia = Dia4()
dia.root = 1
dia.left = 2
dia.mid = 3
dia.leaf = 4
assert (dia.root, dia.left, dia.mid, dia.leaf) == (1, 2, 3, 4)
assert not hasattr(dia, "__dict__")
assert_raises(AttributeError, lambda: setattr(dia, "extra", 5))


# 9. Conflicting 4-level branches cannot be multiply-inherited
class Conflict2L(Dia1):
    __slots__ = ()


class Conflict3L(Conflict2L):
    __slots__ = ("left_only",)


class Conflict2R(Dia1):
    __slots__ = ()


class Conflict3R(Conflict2R):
    __slots__ = ("right_only",)


def make_conflict():
    class Bad4(Conflict3L, Conflict3R):
        __slots__ = ()


assert_raises(TypeError, make_conflict)
assert dia.left == 2 and dia.leaf == 4
c3l = Conflict3L()
c3l.root = 1
c3l.left_only = 2
assert (c3l.root, c3l.left_only) == (1, 2)


# 10. Mutating an intermediate class's __slots__ does not alter L4 layout
L2.__slots__ = ("mutated",)
m4 = L4(1, 2, 3, 4, 5, 6, 7, 8)
assert m4.c == 3
assert_raises(AttributeError, lambda: setattr(m4, "mutated", 99))


# 11. Compact layout check against a 4-level dictful chain when supported
if hasattr(sys, "getsizeof"):
    class D1:
        pass

    class D2(D1):
        pass

    class D3(D2):
        pass

    class D4(D3):
        pass

    dict_equiv = D4()
    for name, val in (
        ("a", 1), ("b", 2), ("c", 3), ("d", 4),
        ("e", 5), ("f", 6), ("g", 7), ("h", 8),
    ):
        setattr(dict_equiv, name, val)

    assert sys.getsizeof(m4) < sys.getsizeof(dict_equiv)


print("test_slots_deep_inheritance: PASS")
