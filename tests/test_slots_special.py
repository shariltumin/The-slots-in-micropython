# Tests for __slots__ interaction with properties, descriptors, special methods,
# weakref, dir(), GC, and sys.getsizeof().
# Run manually with MicroPython (do not run with CPython).

import gc
import sys


def assert_raises(exc_type, fn, *args):
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


# 1. Property backed by slot
class Celsius:
    __slots__ = ("_c",)

    def __init__(self, c):
        self._c = c

    @property
    def c(self):
        return self._c

    @c.setter
    def c(self, val):
        if val < -273.15:
            raise ValueError("below absolute zero")
        self._c = val

    @c.deleter
    def c(self):
        del self._c


t = Celsius(25)
assert t.c == 25
t.c = 30
assert t.c == 30
assert_raises(ValueError, lambda: setattr(t, "c", -300))
del t.c
assert_raises(AttributeError, lambda: t.c)
assert not hasattr(t, "__dict__")


# 2. Frozen / immutable slotted class using __setattr__ / __delattr__ + object.__setattr__
class FrozenPoint:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        object.__setattr__(self, "x", x)
        object.__setattr__(self, "y", y)

    def __setattr__(self, name, value):
        raise AttributeError("immutable")

    def __delattr__(self, name):
        raise AttributeError("immutable")


fp = FrozenPoint(1, 2)
assert fp.x == 1 and fp.y == 2
assert_raises(AttributeError, lambda: setattr(fp, "x", 9))
assert_raises(AttributeError, lambda: delattr(fp, "x"))
assert_raises(AttributeError, lambda: setattr(fp, "z", 3))
assert fp.x == 1 and fp.y == 2


# 3. __getattr__ called for unset slots and missing attributes
class Fallback:
    __slots__ = ("x",)

    def __getattr__(self, name):
        return "fallback:" + name


fb = Fallback()
assert fb.x == "fallback:x"
assert fb.missing == "fallback:missing"
fb.x = 123
assert fb.x == 123
del fb.x
assert fb.x == "fallback:x"


# 4. __slots__ + __dict__: slot takes precedence over __dict__; __dict__ shadows methods
class SlotAndDict:
    __slots__ = ("x", "__dict__")

    def greet(self):
        return "hi"


sad = SlotAndDict()
sad.x = 10
sad.y = 20
assert sad.x == 10 and sad.y == 20
assert sad.__dict__ == {"y": 20}
assert sad.greet() == "hi"
sad.greet = "shadowed"
assert sad.greet == "shadowed"
assert sad.__dict__ == {"y": 20, "greet": "shadowed"}


# 5. Custom descriptor with __set_name__ alongside __slots__
seen_names = []


class Logged:
    def __set_name__(self, owner, name):
        seen_names.append((owner.__name__, name, hasattr(owner, "raw")))

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return obj.raw * 2

    def __set__(self, obj, value):
        obj.raw = value // 2


class WithDesc:
    __slots__ = ("raw",)
    doubled = Logged()


assert seen_names == [("WithDesc", "doubled", True)]
wd = WithDesc()
wd.doubled = 10
assert wd.raw == 5
assert wd.doubled == 10


# 6. __weakref__ entry in __slots__ is accepted without wasting a slot
class WithWeakrefSlot:
    __slots__ = ("x", "__weakref__")


ww = WithWeakrefSlot()
ww.x = 42
assert ww.x == 42
assert_raises(AttributeError, lambda: setattr(ww, "other", 1))
assert not hasattr(ww, "__dict__")

try:
    import weakref
except ImportError:
    weakref = None

if weakref is not None:
    def _make_ref():
        obj = WithWeakrefSlot()
        obj.x = 42
        ref = weakref.ref(obj)
        assert ref() is obj
        return ref

    r = _make_ref()
    gc.collect()
    assert r() is None


# 7. GC traces references stored in compact slotted instances
class Box:
    __slots__ = ("item",)


b = Box()
b.item = [100, 200, 300]
gc.collect()
assert b.item == [100, 200, 300]


# 8. dir() on class and instance
class DirTest:
    __slots__ = ("alpha", "beta")


assert "alpha" in dir(DirTest)
assert "beta" in dir(DirTest)
dt = DirTest()
dt.alpha = 1
assert "alpha" in dir(dt)


# 9. sys.getsizeof() reflects compact layout when available
if hasattr(sys, "getsizeof"):
    class DictObj:
        pass

    class SlotObj:
        __slots__ = ("a", "b", "c")

    d_obj = DictObj()
    d_obj.a = 1
    d_obj.b = 2
    d_obj.c = 3

    s_obj = SlotObj()
    s_obj.a = 1
    s_obj.b = 2
    s_obj.c = 3

    assert sys.getsizeof(s_obj) < sys.getsizeof(d_obj)

print("test_slots_special: PASS")
