# Practical Example 2: Immutable device configuration using __slots__ + __setattr__.
# Run manually with MicroPython.


class DeviceConfig:
    __slots__ = ("node_id", "broker", "port", "poll_ms")

    def __init__(self, node_id, broker, port=1883, poll_ms=1000):
        if port <= 0 or port > 65535:
            raise ValueError("invalid port")
        if poll_ms <= 0:
            raise ValueError("poll_ms must be positive")
        object.__setattr__(self, "node_id", node_id)
        object.__setattr__(self, "broker", broker)
        object.__setattr__(self, "port", port)
        object.__setattr__(self, "poll_ms", poll_ms)

    def __setattr__(self, name, value):
        raise AttributeError("DeviceConfig is immutable")

    def __delattr__(self, name):
        raise AttributeError("DeviceConfig is immutable")

    def __repr__(self):
        return "DeviceConfig(node_id=%r, broker=%r, port=%d, poll_ms=%d)" % (
            self.node_id,
            self.broker,
            self.port,
            self.poll_ms,
        )


cfg = DeviceConfig("esp32-lab-01", "mqtt.local", poll_ms=500)
print(cfg)

for action in (
    lambda: setattr(cfg, "port", 8883),
    lambda: delattr(cfg, "broker"),
    lambda: setattr(cfg, "debug", True),
):
    try:
        action()
    except AttributeError as e:
        print("Rejected mutation:", e)
