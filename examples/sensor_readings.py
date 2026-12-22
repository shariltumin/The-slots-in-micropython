# Practical Example 1: Memory-efficient sensor telemetry buffer using __slots__.
# Run manually with MicroPython.

import gc
import sys


class DictReading:
    def __init__(self, ts, temp_c, humidity, voltage_mv):
        self.ts = ts
        self.temp_c = temp_c
        self.humidity = humidity
        self.voltage_mv = voltage_mv


class SlottedReading:
    __slots__ = ("ts", "temp_c", "humidity", "voltage_mv")

    def __init__(self, ts, temp_c, humidity, voltage_mv):
        self.ts = ts
        self.temp_c = temp_c
        self.humidity = humidity
        self.voltage_mv = voltage_mv


def measure(cls, count):
    gc.collect()
    before = gc.mem_alloc()
    samples = [cls(i, 22.5, 55.0, 3300) for i in range(count)]
    gc.collect()
    after = gc.mem_alloc()
    return samples, after - before


COUNT = 200
dict_samples, dict_bytes = measure(DictReading, COUNT)
slot_samples, slot_bytes = measure(SlottedReading, COUNT)

print("Samples:", COUNT)
print("DictReading total bytes:   ", dict_bytes)
print("SlottedReading total bytes:", slot_bytes)
print("Bytes saved:               ", dict_bytes - slot_bytes)

if hasattr(sys, "getsizeof"):
    print("sizeof(DictReading):   ", sys.getsizeof(dict_samples[0]))
    print("sizeof(SlottedReading):", sys.getsizeof(slot_samples[0]))

# Confirm attribute access and protection against typos
r = slot_samples[0]
print("First reading:", r.ts, r.temp_c, r.humidity, r.voltage_mv)
try:
    r.humdity = 50.0  # typo caught immediately
except AttributeError as e:
    print("Caught typo as expected:", e)
