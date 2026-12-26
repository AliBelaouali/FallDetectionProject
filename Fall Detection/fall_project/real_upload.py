"""WiFi upload helper shared by record_real.py and resend_real.py.

The device cannot write to the PC filesystem directly. After a recording it
posts the CSV to auto_collect.py running on the PC. If that fails, the CSV is
kept on /flash/ and nothing is lost.
"""
from time import ticks_ms, ticks_diff, sleep_ms
import os

import config

TIMEOUT = 45
RETRIES = 2


def wifi_connect():
    try:
        import network
        sta = network.WLAN(network.STA_IF)
        if not sta.active():
            sta.active(True)
        if not sta.isconnected():
            print("wifi: connecting to", config.WIFI_SSID)
            sta.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
            start = ticks_ms()
            while not sta.isconnected():
                if ticks_diff(ticks_ms(), start) > config.WIFI_TIMEOUT_MS:
                    print("wifi: timeout")
                    return None
                sleep_ms(100)
        print("wifi: connected", sta.ifconfig()[0])
        return sta
    except Exception as e:
        print("wifi unavailable:", e)
        return None


def _probe(host, port):
    """Quick GET /ping to detect firewall / wrong IP / server not running."""
    import usocket as socket
    sock = socket.socket()
    sock.settimeout(6)
    try:
        addr = socket.getaddrinfo(host, port)[0][4]
        sock.connect(addr)
        sock.sendall(
            ("GET /ping HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n\r\n"
             % (host, port)).encode())
        reply = sock.recv(100)
        return b"200 OK" in reply
    except Exception as e:
        print("collector probe failed:", e)
        return False
    finally:
        sock.close()


def upload_one(filename, label):
    if not config.AUTO_UPLOAD_REAL:
        print("auto-upload disabled; CSV kept on device")
        return False

    host = config.PC_COLLECT_HOST
    port = config.PC_COLLECT_PORT
    print("uploading", filename, "->", host, ":", port)

    for attempt in range(1, RETRIES + 1):
        stage = "connect"
        if wifi_connect() is None:
            print("UPLOAD FAILED: no wifi; CSV kept on device")
            return False
        if not _probe(host, port):
            print("collector unreachable - check auto_collect.py, PC IP, "
                  "Windows Firewall")
            return False
        print("collector reachable")

        sock = None
        try:
            import usocket as socket
            size = os.stat(filename)[6]
            addr = socket.getaddrinfo(host, port)[0][4]
            sock = socket.socket()
            sock.settimeout(TIMEOUT)
            sock.connect(addr)

            request = (
                "POST /upload/%s HTTP/1.1\r\n"
                "Host: %s:%d\r\n"
                "X-Filename: %s\r\n"
                "Content-Type: application/octet-stream\r\n"
                "Content-Length: %d\r\n"
                "Connection: close\r\n\r\n"
            ) % (label, host, port, filename, size)
            stage = "send headers"
            sock.sendall(request.encode())

            stage = "send body"
            with open(filename, "rb") as source:
                while True:
                    chunk = source.read(4096)
                    if not chunk:
                        break
                    sock.sendall(chunk)

            stage = "wait for reply"
            response = sock.recv(200)
            if b"200 OK" in response:
                print("UPLOAD OK: saved in data_real/%s/" % label)
                return True
            print("UPLOAD HTTP error:", response)

        except Exception as e:
            print("UPLOAD FAILED at '%s' (attempt %d): %r" % (stage, attempt, e))
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

        if attempt < RETRIES:
            print("retrying in 2s...")
            sleep_ms(2000)

    print("CSV kept on device:", filename)
    return False
