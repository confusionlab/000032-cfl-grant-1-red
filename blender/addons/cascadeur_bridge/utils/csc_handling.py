import subprocess
import platform
import os
import json

from . import file_handling
import bpy
from ..addon_info import PACKAGE_NAME


def get_default_csc_exe_path() -> str:
    """
    Returns the default Cascadeur executable path based on the operating system.

    :return str: Default Cascadeur executable path, or an empty string if not found.
    """
    csc_path = {
        "Windows": r"C:\Program Files\Cascadeur\cascadeur.exe",
        "Linux": r"/opt/cascadeur/cascadeur",
        "Darwin": r"/Applications/Cascadeur.app",
    }
    default = csc_path.get(platform.system(), "")
    return default if file_handling.file_exists(default) else ""


class CascadeurHandler:
    def _windows_running(self):
        """Match the configured executable, not another installed Cascadeur."""
        try:
            probe = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                 'Get-Process cascadeur -ErrorAction SilentlyContinue | '
                 'Select-Object -ExpandProperty Path | ConvertTo-Json -Compress'],
                capture_output=True, text=True, timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW)
            paths = json.loads(probe.stdout) if probe.stdout.strip() else []
            if isinstance(paths, str):
                paths = [paths]
            expected = os.path.normcase(os.path.realpath(self.executable_path))
            return any(path and os.path.normcase(os.path.realpath(path)) == expected for path in paths)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return False

    @property
    def csc_exe_path_addon_preference(self) -> str:
        """
        Get the set Cascadeur executable path from the addon's preferences.

        :return str: Cascadeur executable path stored in the addon's preferences.
        """
        preferences = bpy.context.preferences
        addon_prefs = preferences.addons[PACKAGE_NAME].preferences
        return addon_prefs.csc_exe_path

    @property
    def csc_dir(self) -> str:
        """
        Get the root directory of Cascadeur installation.

        :return str: Directory path as a string.
        """
        if self.is_csc_exe_path_valid:
            return (
                self.app_bundle_path
                if platform.system() == "Darwin"
                else os.path.dirname(self.csc_exe_path_addon_preference)
            )

    @property
    def is_csc_exe_path_valid(self) -> bool:
        """
        Check if the Cascadeur executable path is valid.

        :return bool: True if file exists, False otherwise.
        """
        csc_path = self.csc_exe_path_addon_preference
        return bool(csc_path and os.path.isfile(self.executable_path)
                    and os.access(self.executable_path, os.X_OK))

    @property
    def app_bundle_path(self) -> str:
        path = os.path.normpath(os.path.expanduser(self.csc_exe_path_addon_preference))
        if platform.system() == "Darwin" and path.lower().endswith(".app"):
            return path
        if platform.system() == "Darwin" and os.path.basename(os.path.dirname(path)) == "MacOS":
            return os.path.dirname(os.path.dirname(os.path.dirname(path)))
        return path

    @property
    def executable_path(self) -> str:
        path = os.path.expanduser(self.csc_exe_path_addon_preference)
        if platform.system() == "Darwin" and self.app_bundle_path.lower().endswith(".app"):
            return os.path.join(self.app_bundle_path, "Contents", "MacOS", "cascadeur")
        return path

    @property
    def commands_path(self) -> str:
        """
        Get the path to the Cascadeur commands directory.

        :return str: Directory path as a string.
        """
        resources_dir = (
            os.path.join(self.csc_dir, "Contents", "Resources", "resources")
            if platform.system() == "Darwin"
            else os.path.join(self.csc_dir, "resources")
        )
        return os.path.join(resources_dir, "scripts", "python", "commands")

    def start_cascadeur(self) -> None:
        """
        Start Cascadeur using the specified executable path.

        :return: None
        """
        if platform.system() == 'Windows' and self._windows_running():
            return  # Re-launching the open app can bring up Home and lose the script request.
        if platform.system() == "Darwin":
            subprocess.Popen(["/usr/bin/open", "-a", self.app_bundle_path])
        else:
            launcher = subprocess.Popen([self.executable_path], cwd=os.path.dirname(self.executable_path))
            # A running Windows instance receives this launch over IPC. Wait for
            # its forwarding process before sending the script in a second one.
            # Otherwise the activation request can swallow the script request.
            if platform.system() == 'Windows':
                try:
                    launcher.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass  # This is the actual application on a cold start.

    def execute_csc_command(self, command: str) -> None:
        """
        Execute a Cascadeur command using the specified executable path.

        :param command str: Cascadeur command to execute.
        :return: None
        """
        subprocess.Popen(
            [self.executable_path, "--run-script", command],
            cwd=os.path.dirname(self.executable_path),
        )
