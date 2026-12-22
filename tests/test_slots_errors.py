# Negative / error-handling tests for __slots__ definitions in MicroPython.
# Run manually with MicroPython (do not run with CPython).


def assert_raises(exc_type, fn):
    try:
        fn()
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


def make_class(slots, extra=None, bases=()):
    ns = {"__slots__": slots}
    if extra:
        ns.update(extra)
    return type("Bad", bases, ns)


# 1. Non-iterable __slots__
assert_raises(TypeError, lambda: make_class(42))
assert_raises(TypeError, lambda: make_class(None))

# 2. bytes yields ints, not strings
assert_raises(TypeError, lambda: make_class(b"xy"))

# 3. Non-string entries in iterable
assert_raises(TypeError, lambda: make_class(("x", 1)))
assert_raises(TypeError, lambda: make_class([None]))

# 4. Empty string or invalid identifiers
assert_raises(TypeError, lambda: make_class(""))
assert_raises(TypeError, lambda: make_class(("1abc",)))
assert_raises(TypeError, lambda: make_class(("a-b",)))
assert_raises(TypeError, lambda: make_class(("a b",)))
assert_raises(TypeError, lambda: make_class(("foo.bar",)))
assert_raises(TypeError, lambda: make_class(("caf\xe9",)))

# 5. Class variable conflicts
assert_raises(ValueError, lambda: make_class(("x",), {"x": 1}))
assert_raises(ValueError, lambda: make_class(("m",), {"m": lambda self: None}))
assert_raises(ValueError, lambda: make_class(("__slots__",)))
assert_raises(ValueError, lambda: make_class(("__dict__",), {"__dict__": 1}))
assert_raises(ValueError, lambda: make_class(("__new__",), {"__new__": lambda cls: None}))


# class statements automatically populate __module__ and __qualname__ in locals_dict
def def_module_conflict():
    class BadMod:
        __slots__ = ("__module__",)


def def_qualname_conflict():
    class BadQual:
        __slots__ = ("__qualname__",)


assert_raises(ValueError, def_module_conflict)
assert_raises(ValueError, def_qualname_conflict)

# 6. Duplicate __dict__ slot or __dict__ when base already has one
assert_raises(TypeError, lambda: make_class(("__dict__", "__dict__")))


class NormalBase:
    pass


class SlotWithDictBase:
    __slots__ = ("x", "__dict__")


class SlotOnlyBase:
    __slots__ = ("x",)


class SubNoSlots(SlotOnlyBase):
    pass


assert_raises(TypeError, lambda: make_class(("__dict__",), bases=(NormalBase,)))
assert_raises(TypeError, lambda: make_class(("__dict__",), bases=(SlotWithDictBase,)))
assert_raises(TypeError, lambda: make_class(("__dict__",), bases=(SubNoSlots,)))


# 7. Multiple inheritance slot layout conflicts
class A:
    __slots__ = ("a",)


class B:
    __slots__ = ("b",)


assert_raises(TypeError, lambda: make_class((), bases=(A, B)))


class Root:
    __slots__ = ("r",)


class Left(Root):
    __slots__ = ("l",)


class Right(Root):
    __slots__ = ("ri",)


assert_raises(TypeError, lambda: make_class((), bases=(Left, Right)))

# 8. Failed class creation must not corrupt existing base classes
# (A and B remain usable and subclassable individually)
class ASub(A):
    __slots__ = ("a2",)


asub = ASub()
asub.a = 1
asub.a2 = 2
assert asub.a == 1 and asub.a2 == 2

print("test_slots_errors: PASS")
