# Practical Example 4: Lightweight schema serializer using member_descriptor introspection.
# Run manually with MicroPython.


def slot_descriptors(cls):
    # Collect slot descriptors declared on cls and its bases (simple DFS).
    found = []
    seen = set()
    stack = [cls]
    while stack:
        cur = stack.pop()
        if cur is object or cur in seen:
            continue
        seen.add(cur)
        slots = cur.__dict__.get("__slots__")
        if slots:
            names = (slots,) if isinstance(slots, str) else slots
            for name in names:
                if name in ("__dict__", "__weakref__"):
                    continue
                descr = cur.__dict__.get(name)
                if type(descr).__name__ == "member_descriptor":
                    found.append(descr)
        for base in cur.__bases__:
            stack.append(base)
    return found


def to_dict(obj):
    out = {}
    cls = type(obj)
    for descr in slot_descriptors(cls):
        try:
            out[descr.__name__] = descr.__get__(obj, cls)
        except AttributeError:
            pass
    return out


class SensorPacket:
    __slots__ = ("dev", "temp", "rssi")

    def __init__(self, dev, temp, rssi=None):
        self.dev = dev
        self.temp = temp
        if rssi is not None:
            self.rssi = rssi


pkt = SensorPacket("rp2-01", 24.1)
print("Partial packet:", to_dict(pkt))

# Populate missing slot directly via its member_descriptor
SensorPacket.rssi.__set__(pkt, -61)
print("Full packet:", to_dict(pkt))
print("Descriptor info:", SensorPacket.rssi, SensorPacket.rssi.__objclass__)
