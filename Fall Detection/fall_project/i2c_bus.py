"""Find an I2C bus that actually sees the MLX90642.

Tries hardware I2C on G1/G2 first, then software I2C, then swapped pins.
Useful because board revisions and wiring mistakes happen.
"""

import config
from machine import Pin, I2C

try:
    from machine import SoftI2C
except ImportError:
    SoftI2C = None


def make_i2c(expected_addr=0x66, verbose=True):
    attempts = []

    attempts.append(("hardware I2C0 configured pins", lambda: I2C(
        config.I2C_ID,
        scl=Pin(config.I2C_SCL_PIN),
        sda=Pin(config.I2C_SDA_PIN),
        freq=config.I2C_FREQ)))
    attempts.append(("hardware I2C0 swapped pins", lambda: I2C(
        config.I2C_ID,
        scl=Pin(config.I2C_SDA_PIN),
        sda=Pin(config.I2C_SCL_PIN),
        freq=config.I2C_FREQ)))

    if SoftI2C is not None:
        attempts.append(("software I2C configured pins", lambda: SoftI2C(
            scl=Pin(config.I2C_SCL_PIN),
            sda=Pin(config.I2C_SDA_PIN),
            freq=100000)))
        attempts.append(("software I2C swapped pins", lambda: SoftI2C(
            scl=Pin(config.I2C_SDA_PIN),
            sda=Pin(config.I2C_SCL_PIN),
            freq=100000)))

    for name, factory in attempts:
        try:
            bus = factory()
            found = bus.scan()
            if verbose:
                print("I2C %-32s -> %s" % (
                    name, [hex(a) for a in found] if found else "[]"))
            if found:
                if expected_addr not in found:
                    if verbose:
                        print("  warning: expected 0x%02x not in scan" % expected_addr)
                return bus
        except Exception as e:
            if verbose:
                print("I2C %-32s -> error: %s" % (name, e))

    return None
