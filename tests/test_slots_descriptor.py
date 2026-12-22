# Tests for member_descriptor objects and object.__setattr__/__delattr__ with __slots__.
# Run manually with MicroPython (do not run with CPython).


def assert_raises(exc_type, fn, *args):
    try:
        fn(*args)
    except exc_type:
        return
    raise AssertionError("expected %s" % exc_type.__name__)


class Node:
    __slots__ = ("val", "next")


# 1. Descriptor introspection and repr
descr = Node.val
assert type(descr).__name__ == "member_descriptor"
assert repr(descr) == "<member 'val' of 'Node' objects>"
assert descr.__name__ == "val"
assert descr.__objclass__ is Node
assert Node.__dict__["val"] is descr
assert Node.next.__name__ == "next"
assert Node.next.__objclass__ is Node

# 2. Descriptor protocol (__get__, __set__, __delete__)
n = Node()
assert descr.__get__(None, Node) is descr
assert_raises(TypeError, descr.__get__, None, None)
assert_raises(TypeError, descr.__get__, None)
assert_raises(AttributeError, descr.__get__, n, Node)
assert_raises(AttributeError, descr.__delete__, n)

descr.__set__(n, 99)
assert n.val == 99
assert descr.__get__(n, Node) == 99
assert descr.__get__(n) == 99

descr.__delete__(n)
assert not hasattr(n, "val")
assert_raises(AttributeError, descr.__get__, n, Node)

# 3. Descriptor type safety (reject non-instances and unrelated classes)
class Other:
    __slots__ = ("val",)


o = Other()
assert_raises(TypeError, descr.__get__, 123, Node)
assert_raises(TypeError, descr.__get__, o, Other)
assert_raises(TypeError, descr.__set__, o, 1)
assert_raises(TypeError, descr.__delete__, o)

# Copying a descriptor onto an unrelated class must fail safely
Other.stolen = Node.val
assert_raises(TypeError, lambda: o.stolen)
assert_raises(TypeError, lambda: setattr(o, "stolen", 5))
assert_raises(TypeError, lambda: delattr(o, "stolen"))


# 4. Aliasing a descriptor on the same class accesses the same slot
Node.alias = Node.val
n.alias = 7
assert n.val == 7
assert n.alias == 7
del n.alias
assert not hasattr(n, "val")


# 5. Subclass inherits descriptor and passes type check
class ChildNode(Node):
    __slots__ = ("tag",)


cn = ChildNode()
Node.val.__set__(cn, 123)
assert cn.val == 123
assert Node.val.__get__(cn, ChildNode) == 123
cn.tag = "leaf"
assert cn.tag == "leaf"
Node.val.__delete__(cn)
assert not hasattr(cn, "val")
assert cn.tag == "leaf"


# 6. Shadowing a slot descriptor at the class level after class creation
class Shadowed:
    __slots__ = ("x",)


saved_x = Shadowed.x
sh = Shadowed()
sh.x = 10
Shadowed.x = 42
assert sh.x == 42
assert_raises(AttributeError, lambda: setattr(sh, "x", 99))
# Original descriptor still accesses slot storage
assert saved_x.__get__(sh, Shadowed) == 10

del Shadowed.x
assert_raises(AttributeError, lambda: sh.x)
assert_raises(AttributeError, lambda: setattr(sh, "x", 11))
assert saved_x.__get__(sh, Shadowed) == 10


# 7. Subclass shadowing parent slot with a class variable
class Base:
    __slots__ = ("x",)


class SubShadow(Base):
    __slots__ = ()
    x = 555


ss = SubShadow()
assert ss.x == 555
Base.x.__set__(ss, 777)
assert ss.x == 555
assert Base.x.__get__(ss, SubShadow) == 777


# 8. Shadowing a slot descriptor when __dict__ is present
class WithDictShadow:
    __slots__ = ("x", "__dict__")


wds = WithDictShadow()
wds.x = 1
WithDictShadow.x = 200
assert wds.x == 200
wds.x = 300
assert wds.x == 300
assert wds.__dict__ == {"x": 300}


# 9. object.__setattr__ and object.__delattr__ on slot-only and slot+dict instances
n2 = Node()
object.__setattr__(n2, "val", "hello")
assert n2.val == "hello"
assert_raises(AttributeError, object.__setattr__, n2, "bad", 1)
object.__delattr__(n2, "val")
assert not hasattr(n2, "val")
assert_raises(AttributeError, object.__delattr__, n2, "val")
assert_raises(AttributeError, object.__delattr__, n2, "bad")


class Mixed:
    __slots__ = ("s", "__dict__")


mx = Mixed()
object.__setattr__(mx, "s", 10)
object.__setattr__(mx, "d", 20)
assert mx.s == 10
assert mx.d == 20
assert mx.__dict__ == {"d": 20}
object.__delattr__(mx, "s")
object.__delattr__(mx, "d")
assert not hasattr(mx, "s")
assert not hasattr(mx, "d")

print("test_slots_descriptor: PASS")
