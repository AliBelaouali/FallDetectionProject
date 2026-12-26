"""Caregiver notification helpers (Wi-Fi).

Uses `urequests` when present (HTTPS capable). Falls back to a tiny socket
HTTP client for plain http:// webhooks onMicroPython builds without urequests.
No thermal frames, images or personal identifiers are ever sent.
"""

import config

try:
    import urequests as _requests
except ImportError:
    _requests = None


def _json_escape(s):
    return (s.replace('\\', '\\\\').replace('"', '\\"')
             .replace('\n', '\\n').replace('\r', '\\r'))


def _payload(text, event):
    return ('{"device":"%s","event":"%s","text":"%s"}' % (
        _json_escape(config.DEVICE_NAME),
        _json_escape(event),
        _json_escape(text)))


def _socket_post(url, body):
    import socket
    if not url.startswith("http://"):
        print("notify: HTTPS needs urequests on this firmware")
        return False
    rest = url[7:]
    hostpart, _, path = rest.partition('/')
    if ':' in hostpart:
        host, _, port_s = hostpart.partition(':')
        port = int(port_s)
    else:
        host, port = hostpart, 80
    if not path:
        path = ''
    else:
        path = '/' + path
    addr = socket.getaddrinfo(host, port)[0][-1]
    s = socket.socket()
    s.settimeout(8)
    try:
        s.connect(addr)
        req = ('POST %s HTTP/1.1\r\nHost: %s\r\n'
               'Content-Type: application/json\r\n'
               'Content-Length: %d\r\nConnection: close\r\n\r\n%s' % (
                   path, hostpart, len(body), body))
        s.sendall(req.encode())
        resp = s.recv(256)
        print("notify:", resp.split(b'\r\n')[0].decode())
        return True
    except Exception as e:
        print("notify failed:", e)
        return False
    finally:
        s.close()


def send(text, event="fall_alert"):
    """Send a short text alert. Returns True if a delivery was attempted."""
    sent = False
    if config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID:
        url = ("https://api.telegram.org/bot%s/sendMessage?chat_id=%s&text=%s"
               % (config.TELEGRAM_TOKEN, config.TELEGRAM_CHAT_ID,
                  text.replace(' ', '%20')))
        if _requests is not None:
            try:
                r = _requests.get(url)
                print("telegram:", r.status_code)
                r.close()
                sent = True
            except Exception as e:
                print("telegram failed:", e)
        else:
            print("telegram needs urequests/HTTPS firmware")
    body = _payload(text, event)
    if config.ALERT_URL:
        if _requests is not None:
            try:
                r = _requests.post(
                    config.ALERT_URL, data=body,
                    headers={'Content-Type': 'application/json'})
                print("webhook:", r.status_code)
                r.close()
                sent = True
            except Exception as e:
                print("webhook failed:", e)
                sent = _socket_post(config.ALERT_URL, body)
        else:
            sent = _socket_post(config.ALERT_URL, body)
    if not sent:
        print("notify: no destination configured or delivery failed")
    return sent
