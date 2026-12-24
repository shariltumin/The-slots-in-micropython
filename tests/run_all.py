# Manual test runner for MicroPython __slots__ test suite.
# Usage: ./micropython tests/run_all.py

import test_slots_basic
import test_slots_descriptor
import test_slots_inheritance
import test_slots_deep_inheritance
import test_slots_special
import test_slots_errors

print("All __slots__ tests passed.")
