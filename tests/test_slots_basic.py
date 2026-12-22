# Basic __slots__ tests for MicroPython.
# Run manually with MicroPython (do not run with CPython).


def assert_raises(exc_type, fn, *args):
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


# 1. Tuple __slots__
class Point:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x = x
        self.y = y


p = Point(3, 4)
assert p.x == 3
assert p.y == 4
p.x = 10
assert p.x == 10
assert hasattr(p, "x")
assert getattr(p, "x") == 10
assert getattr(p, "missing", 99) == 99
assert not hasattr(p, "missing")
assert not hasattr(p, "__dict__")
assert_raises(AttributeError, lambda: p.__dict__)
assert_raises(AttributeError, lambda: setattr(p, "z", 5))
assert_raises(AttributeError, lambda: setattr(p, "__dict__", {}))
assert_raises(AttributeError, lambda: delattr(p, "z"))

# Delete and re-assign slot
del p.x
assert not hasattr(p, "x")
assert_raises(AttributeError, lambda: p.x)
assert_raises(AttributeError, lambda: delattr(p, "x"))
assert getattr(p, "x", "unset") == "unset"
p.x = None
assert hasattr(p, "x")
assert p.x is None
del p.x
assert not hasattr(p, "x")


# 2. Single string __slots__ (must create one slot named "value", not v/a/l/u/e)
class Single:
    __slots__ = "value"


s = Single()
assert not hasattr(s, "value")
s.value = 42
assert s.value == 42
assert_raises(AttributeError, lambda: setattr(s, "v", 1))
assert not hasattr(s, "__dict__")


# 3. List, set, dict, and generator __slots__
class FromList:
    __slots__ = ["a", "b"]


fl = FromList()
fl.a = 1
fl.b = 2
assert fl.a == 1 and fl.b == 2
assert_raises(AttributeError, lambda: setattr(fl, "c", 3))


class FromSet:
    __slots__ = {"alpha", "beta"}


fs = FromSet()
fs.alpha = 10
fs.beta = 20
assert fs.alpha + fs.beta == 30
assert_raises(AttributeError, lambda: setattr(fs, "gamma", 30))


class FromDict:
    __slots__ = {"temp": "Celsius", "hum": "Percent"}


fd = FromDict()
fd.temp = 23.5
fd.hum = 60
assert fd.temp == 23.5 and fd.hum == 60
assert_raises(AttributeError, lambda: setattr(fd, "pressure", 1013))


class FromGen:
    __slots__ = (name for name in ("r", "g", "b"))


fg = FromGen()
fg.r = 255
fg.g = 128
fg.b = 0
assert (fg.r, fg.g, fg.b) == (255, 128, 0)
assert_raises(AttributeError, lambda: setattr(fg, "a", 1))


# 4. Empty __slots__ (no dict, zero slots)
class EmptyTuple:
    __slots__ = ()


et = EmptyTuple()
assert not hasattr(et, "__dict__")
assert_raises(AttributeError, lambda: et.__dict__)
assert_raises(AttributeError, lambda: setattr(et, "x", 1))


class EmptyList:
    __slots__ = []


el = EmptyList()
assert not hasattr(el, "__dict__")
assert_raises(AttributeError, lambda: setattr(el, "x", 1))


# 5. Duplicate slot names within the same class are allowed (deduplicated internally)
class DupSlots:
    __slots__ = ("x", "y", "x")


ds = DupSlots()
ds.x = 7
ds.y = 8
assert ds.x == 7 and ds.y == 8
assert DupSlots.__slots__ == ("x", "y", "x")
assert_raises(AttributeError, lambda: setattr(ds, "z", 9))


# 6. Class attributes readable via instance, cannot be shadowed on dictless instance
class WithClassAttr:
    __slots__ = ("x",)
    SCALE = 10

    def scaled(self):
        return self.x * self.SCALE


wc = WithClassAttr()
wc.x = 3
assert wc.SCALE == 10
assert wc.scaled() == 30
assert_raises(AttributeError, lambda: setattr(wc, "SCALE", 20))
assert wc.SCALE == 10
assert wc.__slots__ == ("x",)
assert_raises(AttributeError, lambda: setattr(wc, "__slots__", ()))


# 7. Mutating cls.__slots__ after class creation does not change instance layout
class Mutated:
    __slots__ = ("a",)


Mutated.__slots__ = ("b",)
m = Mutated()
m.a = 123
assert m.a == 123
assert_raises(AttributeError, lambda: setattr(m, "b", 456))


# 8. Dynamic class creation via type()
Dyn = type("Dyn", (), {"__slots__": ("k", "v")})
d = Dyn()
d.k = "mode"
d.v = "auto"
assert d.k == "mode" and d.v == "auto"
assert not hasattr(d, "__dict__")
assert_raises(AttributeError, lambda: setattr(d, "extra", 1))


# 9. Multiple instances do not share slot storage
p1 = Point(1, 2)
p2 = Point(3, 4)
p1.x = 100
assert p1.x == 100 and p2.x == 3
assert p1.y == 2 and p2.y == 4

print("test_slots_basic: PASS")
