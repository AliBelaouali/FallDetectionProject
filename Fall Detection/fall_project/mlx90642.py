"""Minimal MicroPython driver for the Melexis MLX90642 (32x24 thermal array).

Register map and command formats follow the Melexis MLX90642 datasheet rev 003
and the official melexis/mlx90642-library (Apache-2.0).

Temperature words in RAM are signed two's complement, value = degrees C * 50.
This driver returns those signed words so no precision is lost. Divide by 50.0
to obtain degrees Celsius.
"""

from array import array
from time import sleep_ms, ticks_ms, ticks_diff

TO_DATA = 0x342C
FLAGS = 0x3C14
APP_CONFIG = 0x11F4
REFRESH_RATE = 0x11F0
CONFIG_OPCODE = bytes((0x3A, 0x2E))
CMD_OPCODE = bytes((0x01, 0x80))
CMD_START_SYNC = 0x0001
CMD_ADDRESSED_RESET = 0x0006
CMD_SLEEP = 0x0007
MEAS_MODE_MASK = 0x0800
OUTPUT_FORMAT_MASK = 0x0100
REFRESH_MASK = 0x0007
READY_MASK = 0x0100
BUSY_MASK = 0x0001
N_PIXELS = 768
FW_VER1 = 0xFFF8
FW_VER2 = 0xFFFA


class MLX90642:
    def __init__(self, i2c, addr=0x66):
        self.i2c = i2c
        self.addr = addr
        self.step_mode = False
        self.refresh_ms = 125
        self.raw = array('h', [0 for _ in range(N_PIXELS)])
        self._check_id()

    # ---------- low-level I2C ----------
    def _read_words(self, start, count):
        """Block read of `count` 16-bit words, big-endian, starting at `start`."""
        out = array('H', [0 for _ in range(count)])
        offset = 0
        while offset < count:
            # Keep transfers comfortably below common ESP32/MicroPython I2C
            # buffer limits. A failed large transfer invalidates the frame.
            chunk = min(count - offset, 32)  # 64 bytes per transaction
            buf = None
            for attempt in range(3):
                try:
                    buf = self.i2c.readfrom_mem(
                        self.addr, start + offset * 2, chunk * 2, addrsize=16)
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    sleep_ms(10)
            for i in range(chunk):
                out[offset + i] = (buf[2 * i] << 8) | buf[2 * i + 1]
            offset += chunk
        return out

    def _write_config(self, reg, value):
        value &= 0xFFFF
        frame = bytes((CONFIG_OPCODE[0], CONFIG_OPCODE[1],
                       reg >> 8, reg & 0xFF,
                       value >> 8, value & 0xFF))
        self.i2c.writeto(self.addr, frame)
        sleep_ms(20)  # EEPROM write time

    def _command(self, cmd):
        frame = bytes((CMD_OPCODE[0], CMD_OPCODE[1], cmd >> 8, cmd & 0xFF))
        self.i2c.writeto(self.addr, frame)

    def _read_word(self, reg):
        w = self._read_words(reg, 1)
        return w[0]

    def _check_id(self):
        id_words = self._read_words(0x1230, 4)
        if id_words[0] == 0xFFFF and id_words[1] == 0xFFFF:
            raise OSError("MLX90642 not found at I2C 0x%02X" % self.addr)
        self.device_id = id_words

    def firmware_version(self):
        """Return firmware words, e.g. (1, 16, 5). Step mode needs >= 1.16.5."""
        w = self._read_words(FW_VER1, 2)
        hi, lo = w[0], w[1]
        return ((hi >> 8) & 0xFF, hi & 0xFF, (lo >> 8) & 0xFF)

    def init(self, timeout_ms=1200):
        """Prepare a clean measurement and wait for the first READY frame."""
        self.clear_ready()
        self._command(CMD_START_SYNC)
        sleep_ms(self.refresh_ms)
        return self.wait_ready(timeout_ms)

    # ---------- configuration ----------
    def reset(self):
        self._command(CMD_ADDRESSED_RESET)
        sleep_ms(15)

    def configure(self, refresh_code=4, step_mode=True):
        """Set temperature output, refresh rate and measurement mode."""
        # A previous run may have put the sensor to sleep. Wake and reset
        # so RAM/config reads always start from a known state.
        self.wake()
        self.reset()
        app = self._read_word(APP_CONFIG)
        app &= ~OUTPUT_FORMAT_MASK          # linearised object temperature
        if step_mode:
            app |= MEAS_MODE_MASK           # step mode
        else:
            app &= ~MEAS_MODE_MASK          # continuous mode
        self._write_config(APP_CONFIG, app)
        sleep_ms(30)

        rate = self._read_word(REFRESH_RATE)
        if rate & REFRESH_MASK < 2:
            rate = (rate & ~REFRESH_MASK) | 2
        rate = (rate & ~REFRESH_MASK) | (refresh_code & REFRESH_MASK)
        self._write_config(REFRESH_RATE, rate)
        sleep_ms(30)

        actual = self._read_word(APP_CONFIG)
        self.step_mode = bool(actual & MEAS_MODE_MASK)
        rate_actual = self._read_word(REFRESH_RATE) & REFRESH_MASK
        if rate_actual < 2:
            rate_actual = 2
        self.refresh_ms = 2000 >> rate_actual
        # Start a clean frame so continuous mode has valid RAM data.
        self.init()
        return self.step_mode

    def clear_ready(self):
        # A single-cell read at 0x342C clears the READY flag.
        self._read_word(TO_DATA)

    def flags(self):
        w = self._read_word(FLAGS)
        return bool(w & READY_MASK), bool(w & BUSY_MASK)

    def wait_ready(self, timeout_ms=1200):
        start = ticks_ms()
        while True:
            ready, busy = self.flags()
            if ready and not busy:
                return True
            if ticks_diff(ticks_ms(), start) > timeout_ms:
                return False
            sleep_ms(2)

    # ---------- frame capture ----------
    def capture(self, timeout_ms=1200):
        """Start/wait for one frame and return signed temperature words."""
        if self.step_mode:
            self.clear_ready()
            self._command(CMD_START_SYNC)
            sleep_ms(self.refresh_ms)
        if not self.wait_ready(timeout_ms):
            # One recovery attempt: restart measurement from a clean state.
            if not self.init(timeout_ms):
                raise OSError("MLX90642 frame timeout")
        words = self._read_words(TO_DATA, N_PIXELS)
        for i in range(N_PIXELS):
            v = words[i]
            self.raw[i] = v - 0x10000 if v & 0x8000 else v
        # Clear READY so the next wait_ready() observes the next frame.
        self.clear_ready()
        return self.raw

    def sensor_temperature_c(self):
        w = self._read_word(0x3A2C)
        if w & 0x8000:
            w -= 0x10000
        return w / 100.0

    def sleep(self):
        self._command(CMD_SLEEP)

    def wake(self):
        # One-byte general wake-up opcode, see datasheet figure 11.
        self.i2c.writeto(self.addr, bytes((0x57,)))
        sleep_ms(5)
