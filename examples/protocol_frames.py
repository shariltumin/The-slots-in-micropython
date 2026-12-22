# Practical Example 3: Compact protocol frame hierarchy and slotted Exception subclass.
# Run manually with MicroPython.


class FrameError(Exception):
    __slots__ = ("code", "frame_id")

    def __init__(self, msg, code, frame_id=None):
        super().__init__(msg)
        self.code = code
        self.frame_id = frame_id


class Frame:
    __slots__ = ("frame_id", "seq")

    def __init__(self, frame_id, seq):
        self.frame_id = frame_id
        self.seq = seq


class TelemetryFrame(Frame):
    __slots__ = ("sensor_id", "value")

    def __init__(self, seq, sensor_id, value):
        super().__init__(0x10, seq)
        self.sensor_id = sensor_id
        self.value = value


class CommandFrame(Frame):
    __slots__ = ("opcode", "arg")

    def __init__(self, seq, opcode, arg):
        super().__init__(0x20, seq)
        self.opcode = opcode
        self.arg = arg


def validate_frame(frame):
    if frame.seq < 0:
        raise FrameError("negative sequence", 0x01, frame.frame_id)


tf = TelemetryFrame(1, "bmp280", 1013.25)
cf = CommandFrame(2, "SLEEP", 300)
validate_frame(tf)
validate_frame(cf)
print("Telemetry:", tf.frame_id, tf.seq, tf.sensor_id, tf.value)
print("Command:", cf.frame_id, cf.seq, cf.opcode, cf.arg)

try:
    validate_frame(CommandFrame(-1, "REBOOT", 0))
except FrameError as err:
    print("FrameError:", err, "code=", err.code, "frame_id=", err.frame_id)
