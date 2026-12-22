# Tests for __slots__ inheritance, __dict__ rules, multiple inheritance, and native bases.
# Run manually with MicroPython (do not run with CPython).


def assert_raises(exc_type, fn, *args):
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


# 1. Single inheritance: slotted -> slotted
class Base:
    __slots__ = ("a", "b")

    def __init__(self, a, b):
        self.a = a
        self.b = b


class SubSlotted(Base):
    __slots__ = ("c",)

    def __init__(self, a, b, c):
        super().__init__(a, b)
        self.c = c


ss = SubSlotted(1, 2, 3)
assert (ss.a, ss.b, ss.c) == (1, 2, 3)
assert not hasattr(ss, "__dict__")
assert_raises(AttributeError, lambda: setattr(ss, "d", 4))


# 2. Single inheritance: slotted -> empty __slots__ stays dictless
class SubEmpty(Base):
    __slots__ = ()


se = SubEmpty(10, 20)
assert (se.a, se.b) == (10, 20)
assert not hasattr(se, "__dict__")
assert_raises(AttributeError, lambda: setattr(se, "c", 30))


# 3. Single inheritance: slotted -> no __slots__ adds __dict__
class SubWithDict(Base):
    pass


swd = SubWithDict(5, 6)
assert (swd.a, swd.b) == (5, 6)
assert hasattr(swd, "__dict__")
swd.extra = 99
assert swd.extra == 99
assert swd.__dict__ == {"extra": 99}
# Slot values must remain in slot storage, not __dict__
swd.a = 50
assert swd.a == 50
assert "a" not in swd.__dict__


# 4. Single inheritance: normal dict class -> slotted subclass keeps __dict__
class NormalBase:
    pass


class SlottedOverNormal(NormalBase):
    __slots__ = ("s",)


sn = SlottedOverNormal()
sn.s = 11
sn.dyn = 22
assert sn.s == 11 and sn.dyn == 22
assert sn.__dict__ == {"dyn": 22}


# 5. Single inheritance: normal dict class -> empty __slots__ still has __dict__
class EmptyOverNormal(NormalBase):
    __slots__ = ()


en = EmptyOverNormal()
en.anything = 42
assert en.anything == 42
assert en.__dict__ == {"anything": 42}


# 6. Single inheritance: explicit __dict__ in subclass of slot-only class
class AddDict(Base):
    __slots__ = ("c", "__dict__")


ad = AddDict(1, 2)
ad.c = 3
ad.extra = 4
assert (ad.a, ad.b, ad.c, ad.extra) == (1, 2, 3, 4)
assert ad.__dict__ == {"extra": 4}


# 7. Subclass redeclaring parent slot allocates its own distinct slot
class Redecl(Base):
    __slots__ = ("a",)


rd = Redecl(1, 2)
rd.a = 100
Base.a.__set__(rd, 200)
assert rd.a == 100
assert Redecl.a.__get__(rd, Redecl) == 100
assert Base.a.__get__(rd, Redecl) == 200
assert rd.b == 2


# 8. __slots__ = ("__dict__",) alone behaves like a dictful class
class OnlyDictSlot:
    __slots__ = ("__dict__",)


ods = OnlyDictSlot()
ods.foo = "bar"
assert ods.foo == "bar"
assert ods.__dict__ == {"foo": "bar"}


# 9. Multiple inheritance: empty slotted mixin + slotted base stays dictless
class Mixin:
    __slots__ = ()

    def sum_ab(self):
        return self.a + self.b


class WithMixin(Base, Mixin):
    __slots__ = ("c",)


wm = WithMixin(4, 5)
wm.c = 6
assert wm.sum_ab() == 9
assert wm.c == 6
assert not hasattr(wm, "__dict__")
assert_raises(AttributeError, lambda: setattr(wm, "d", 7))


# 10. Multiple inheritance: dictful mixin + slotted base gets __dict__
class DictMixin:
    pass


class WithDictMixin(Base, DictMixin):
    __slots__ = ("c",)


wdm = WithDictMixin(1, 2)
wdm.c = 3
wdm.extra = 4
assert (wdm.a, wdm.b, wdm.c, wdm.extra) == (1, 2, 3, 4)
assert wdm.__dict__ == {"extra": 4}


# 11. Diamond inheritance sharing a single solid_base
class Root:
    __slots__ = ("r",)


class Left(Root):
    __slots__ = ()


class Right(Root):
    __slots__ = ()


class Diamond(Left, Right):
    __slots__ = ("d",)


dm = Diamond()
dm.r = 10
dm.d = 20
assert dm.r == 10 and dm.d == 20
assert not hasattr(dm, "__dict__")
assert_raises(AttributeError, lambda: setattr(dm, "x", 1))


# 12. Diamond inheritance where one branch extends Root with a new slot
class RightExt(Root):
    __slots__ = ("rx",)


class DiamondExt(Left, RightExt):
    __slots__ = ("d",)


dme = DiamondExt()
dme.r = 1
dme.rx = 2
dme.d = 3
assert (dme.r, dme.rx, dme.d) == (1, 2, 3)
assert not hasattr(dme, "__dict__")


# 13. Native base subclass: Exception with __slots__
class ProtocolError(Exception):
    __slots__ = ("code",)

    def __init__(self, msg, code):
        self.code = code  # verify slot write works before super().__init__()
        super().__init__(msg)


try:
    raise ProtocolError("bad crc", 0xE1)
except ProtocolError as exc:
    assert exc.code == 0xE1
    assert exc.args == ("bad crc",)
    assert not hasattr(exc, "__dict__")
    assert_raises(AttributeError, lambda: setattr(exc, "extra", 1))


# 14. Native base subclass: list with __slots__
class TaggedList(list):
    __slots__ = ("tag",)

    def __init__(self, tag, items):
        super().__init__(items)
        self.tag = tag


tl = TaggedList("samples", [1, 2])
tl.append(3)
assert tl.tag == "samples"
assert list(tl) == [1, 2, 3]
assert not hasattr(tl, "__dict__")
assert_raises(AttributeError, lambda: setattr(tl, "extra", 9))


# 15. Multiple inheritance mixing native base and slotted base
class TaggedException(Exception, Base):
    __slots__ = ()

    def __init__(self, msg, a, b):
        super().__init__(msg)
        self.a = a
        self.b = b


te = TaggedException("err", 7, 8)
assert te.args == ("err",)
assert te.a == 7 and te.b == 8
assert Base.a.__get__(te, TaggedException) == 7
assert not hasattr(te, "__dict__")


# 16. Custom __new__ with super().__new__
class CustomNew:
    __slots__ = ("x",)

    def __new__(cls, x):
        inst = super().__new__(cls)
        inst.x = x * 2
        return inst


cn = CustomNew(21)
assert cn.x == 42
assert not hasattr(cn, "__dict__")
assert_raises(AttributeError, lambda: setattr(cn, "y", 1))

print("test_slots_inheritance: PASS")
