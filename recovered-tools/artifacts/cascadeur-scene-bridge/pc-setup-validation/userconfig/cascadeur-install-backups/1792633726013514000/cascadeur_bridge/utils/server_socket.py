"""Framed local bridge messages, polled by Blender's modal timer."""
import json
import select
import socket

from . import config_handling


class ServerSocket:
    _header = 64
    _host = '127.0.0.1'
    _port = config_handling.get_config_parameter('Addon Settings', 'port', fallback=53145, data_type=int)
    _format = 'utf-8'

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind((self._host, self._port))
            self.sock.listen(1)
        except Exception:
            self.sock.close()
            raise
        self.client_socket = None
        self._buffer = bytearray()
        self._expected = None

    def run(self):
        if not self.client_socket and select.select([self.sock], [], [], 0)[0]:
            self.client_socket, _ = self.sock.accept()
            self.client_socket.setblocking(False)

    def send_message(self, message):
        data = json.dumps(message, ensure_ascii=False).encode(self._format)
        self.client_socket.settimeout(2)
        try:
            self.client_socket.sendall(str(len(data)).encode().ljust(self._header) + data)
        finally:
            self.client_socket.setblocking(False)
        return True

    def poll_message(self):
        closed = False
        while select.select([self.client_socket], [], [], 0)[0]:
            chunk = self.client_socket.recv(65536)
            if not chunk:
                if self._buffer:
                    closed = True
                    break
                raise ConnectionError('Cascadeur closed the bridge connection before finishing.')
            self._buffer.extend(chunk)
        if self._expected is None and len(self._buffer) >= self._header:
            self._expected = int(self._buffer[:self._header])
            del self._buffer[:self._header]
            if not 0 < self._expected <= 16 * 1024 * 1024:
                raise ValueError('Invalid bridge response length')
        if self._expected is not None and len(self._buffer) >= self._expected:
            data = bytes(self._buffer[:self._expected])
            del self._buffer[:self._expected]
            self._expected = None
            return json.loads(data.decode(self._format))
        if closed:
            raise ConnectionError('Cascadeur sent an incomplete bridge response.')
        return None

    def receive_message(self):
        # Kept for scripts which use the original synchronous bridge API.
        import time
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            message = self.poll_message()
            if message is not None:
                return message
            time.sleep(.02)
        raise TimeoutError('Cascadeur did not finish within ten minutes.')

    def close(self):
        for sock in (self.client_socket, self.sock):
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass
        self.client_socket = None
