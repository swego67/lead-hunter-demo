"""Bind loopback HTTP without choosing a port browsers refuse to navigate to.

Port 0 remains OS-selected; rejected bindings are closed before retrying.
Reference checked 2026-11-17: https://fetch.spec.whatwg.org/#port-blocking
and Chromium net/base/port_util.cc. No browser security overrides are used.
"""
from http.server import ThreadingHTTPServer as _ThreadingHTTPServer


class ThreadingHTTPServer(_ThreadingHTTPServer):
    """Absorb a browser's parallel asset/reload burst on the loopback listener.

    Python 3.13 defaults to five queued connections. On Windows a reload can
    refuse the main JS module while fonts, CSS and cancelled API reads occupy
    that queue. This is a bounded incoming backlog, not more external requests.
    """
    request_queue_size = 64


BLOCKED_PORTS = frozenset({
    0, 1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53,
    69, 77, 79, 87, 95, 101, 102, 103, 104, 109, 110, 111, 113, 115, 117,
    119, 123, 135, 137, 139, 143, 161, 179, 389, 427, 465, 512, 513, 514,
    515, 526, 530, 531, 532, 540, 548, 554, 556, 563, 587, 601, 636, 989,
    990, 993, 995, 1719, 1720, 1723, 2049, 3659, 4045, 4190, 5060, 5061,
    6000, 6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080,
})


def create_local_server(handler, port=0):
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError('Укажите порт 0..65535')
    if port and port in BLOCKED_PORTS:
        raise ValueError('Этот порт блокируется браузерами. Выберите другой или укажите --port 0.')
    for _ in range(32):
        server = ThreadingHTTPServer(('127.0.0.1', port), handler)
        if server.server_port not in BLOCKED_PORTS:
            server.daemon_threads = True
            return server
        server.server_close()
    raise OSError('Не удалось выбрать доступный браузеру локальный порт. Повторите запуск.')
