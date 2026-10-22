import configparser
import json
from pathlib import Path
import socket

config = configparser.ConfigParser()
config.read(Path(__file__).with_name('settings.cfg'))


class ClientSocket:
    _header = 64
    _host = '127.0.0.1'
    _port = config.getint('Addon Settings', 'port', fallback=53145)
    _format = 'utf-8'

    def __init__(self):
        self.client_socket = socket.create_connection((self._host, self._port), timeout=30)
        self.client_socket.settimeout(600)

    def send_message(self, message):
        data = json.dumps(message, ensure_ascii=False).encode(self._format)
        self.client_socket.sendall(str(len(data)).encode().ljust(self._header) + data)
        return True

    def receive_message(self):
        def exact(n):
            data = bytearray()
            while len(data) < n:
                chunk = self.client_socket.recv(n-len(data))
                if not chunk:
                    raise ConnectionError('Blender disconnected from the bridge.')
                data.extend(chunk)
            return bytes(data)
        size = int(exact(self._header))
        if not 0 < size <= 16 * 1024 * 1024:
            raise ValueError('Invalid bridge request length')
        return json.loads(exact(size).decode(self._format))

    def close(self):
        self.client_socket.close()
