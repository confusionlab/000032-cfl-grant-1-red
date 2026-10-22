"""Diagnostic transport for the installed scene command (no bpy required).

python3 tools/cascadeur_scene_request.py request.json response.json
"""
import json
import configparser
from pathlib import Path
import socket
import subprocess
import sys


def request(payload, executable='/Applications/Cascadeur.app/Contents/MacOS/cascadeur', port=None):
    if port is None:
        config = configparser.ConfigParser()
        config.read(Path(executable).parents[1] / 'Resources/resources/scripts/python/commands/externals/settings.cfg')
        port = config.getint('Addon Settings', 'port', fallback=53145)
    def exact(client, count):
        data = bytearray()
        while len(data) < count:
            chunk = client.recv(count-len(data))
            if not chunk:
                raise ConnectionError('Cascadeur disconnected')
            data.extend(chunk)
        return bytes(data)
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', port))
        server.listen(1)
        server.settimeout(60)
        process = subprocess.Popen([executable, '--run-script', 'commands.externals.cascadeur_scene'],
                                   cwd=str(Path(executable).parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with server.accept()[0] as client:
            client.settimeout(600)
            data = json.dumps(payload).encode()
            client.sendall(str(len(data)).encode().ljust(64) + data)
            while True:
                size = int(exact(client, 64))
                if not 0 < size < 16 * 1024 * 1024:
                    raise ValueError('Invalid Cascadeur message size')
                response = json.loads(exact(client, size))
                if response.get('status') != 'progress':
                    return response
                print(response['message'], flush=True)


if __name__ == '__main__':
    result = request(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2))
    print(json.dumps({key: value for key, value in result.items() if key != 'metadata'}, indent=2))
    sys.exit(0 if result.get('status') == 'success' else 1)
