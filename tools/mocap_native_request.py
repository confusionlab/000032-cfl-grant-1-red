"""Local, process-checked transport for the separate Motion Library command."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time

PORT = 53147


class CascadeurBusyError(RuntimeError):
    pass


def request(executable, payload):
    executable = str(Path(executable).resolve())
    if os.name != 'nt':
        raise RuntimeError('Native Cascadeur transfer is configured on Windows only.')
    environment = dict(os.environ, RED_MOTION_CASCADEUR=executable)
    def gui_pid(require_responsive=False):
        p = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
            "$motionInstances = @(Get-Process cascadeur -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $env:RED_MOTION_CASCADEUR -and $_.MainWindowHandle -ne 0 }); "
            "if ($motionInstances.Count -eq 1 -and !$motionInstances[0].Responding) { Write-Output 'BUSY' }; $motionInstances | Select-Object -ExpandProperty Id"],
            env=environment, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        values = p.stdout.split()
        if require_responsive and 'BUSY' in values:
            raise CascadeurBusyError('Cascadeur is not responding. Recover its current session before copying again; the selected FBX is retained.')
        ids = [int(n) for n in values if n != 'BUSY']
        if len(ids) > 1:
            raise RuntimeError('Keep only one instance of the configured Cascadeur open.')
        return ids[0] if ids else None
    if not gui_pid():
        subprocess.Popen([executable], cwd=str(Path(executable).parent))
        deadline = time.monotonic() + 100
        stable = 0
        while stable < 3:
            if time.monotonic() > deadline:
                raise TimeoutError('Open the configured Cascadeur and try again.')
            try:
                stable = stable + 1 if gui_pid(require_responsive=True) else 0
            except CascadeurBusyError:
                stable = 0
            time.sleep(1)
    payload = dict(payload, expected_pid=gui_pid(require_responsive=True))
    def exact(client, size):
        value = b''
        while len(value) < size:
            part = client.recv(size - len(value))
            if not part:
                raise ConnectionError('Cascadeur disconnected')
            value += part
        return value
    with socket.socket() as server:
        server.bind(('127.0.0.1', PORT))
        server.listen(1)
        server.settimeout(90)
        # Queue exactly one command. Re-launching while the GUI is occupied can
        # leave duplicate callbacks waiting after an operation has completed.
        subprocess.Popen([executable, '--run-script', 'scripts.dance_library'], cwd=str(Path(executable).parent))
        try:
            client, _ = server.accept()
        except socket.timeout as error:
            raise TimeoutError('Cascadeur did not answer. Check its current dialog/event log before trying again.') from error
        with client:
            client.settimeout(600)
            data = json.dumps(payload).encode()
            client.sendall(str(len(data)).encode().ljust(64) + data)
            count = int(exact(client, 64))
            if not 0 < count < 8 * 1024 * 1024:
                raise ValueError('Invalid native response')
            result = json.loads(exact(client, count))
            if result.get('status') != 'completed':
                raise RuntimeError(result.get('message', str(result)))
            return result


if __name__ == '__main__':
    import sys
    payload = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig'))
    print(json.dumps(request(sys.argv[1], payload), indent=2))
