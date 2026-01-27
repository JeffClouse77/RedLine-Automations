"""Cross-platform OS adapter interface and implementations."""

from __future__ import annotations

import platform
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path


class OSAdapter(ABC):
    """Abstract base for OS-specific operations."""

    @abstractmethod
    def open_app(self, app_name: str) -> str:
        ...

    @abstractmethod
    def open_file_or_url(self, target: str) -> str:
        ...

    @abstractmethod
    def focus_window(self, title: str) -> str:
        ...

    @abstractmethod
    def list_windows(self) -> list[str]:
        ...

    @abstractmethod
    def move_to_trash(self, path: str) -> bool:
        ...

    @property
    @abstractmethod
    def platform_name(self) -> str:
        ...


class LinuxAdapter(OSAdapter):
    platform_name = "linux"

    def open_app(self, app_name: str) -> str:
        try:
            subprocess.Popen(
                [app_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            return f"Launched {app_name}"
        except FileNotFoundError:
            return f"Application not found: {app_name}"

    def open_file_or_url(self, target: str) -> str:
        try:
            subprocess.Popen(
                ["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            return f"Opened {target}"
        except FileNotFoundError:
            return "xdg-open not available"

    def focus_window(self, title: str) -> str:
        if not shutil.which("wmctrl"):
            return "wmctrl not installed - cannot focus windows"
        result = subprocess.run(
            ["wmctrl", "-a", title], capture_output=True, text=True
        )
        if result.returncode == 0:
            return f"Focused window: {title}"
        return f"Could not find window: {title}"

    def list_windows(self) -> list[str]:
        if not shutil.which("wmctrl"):
            return ["wmctrl not installed"]
        result = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True)
        return result.stdout.strip().split("\n") if result.stdout.strip() else []

    def move_to_trash(self, path: str) -> bool:
        if shutil.which("gio"):
            r = subprocess.run(["gio", "trash", path], capture_output=True)
            return r.returncode == 0
        if shutil.which("trash-put"):
            r = subprocess.run(["trash-put", path], capture_output=True)
            return r.returncode == 0
        return False


class MacOSAdapter(OSAdapter):
    platform_name = "macos"

    def open_app(self, app_name: str) -> str:
        result = subprocess.run(
            ["open", "-a", app_name], capture_output=True, text=True
        )
        if result.returncode == 0:
            return f"Launched {app_name}"
        return f"Failed to launch {app_name}: {result.stderr.strip()}"

    def open_file_or_url(self, target: str) -> str:
        subprocess.Popen(["open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opened {target}"

    def focus_window(self, title: str) -> str:
        script = f'''
        tell application "System Events"
            set targetProcess to first process whose name contains "{title}"
            set frontmost of targetProcess to true
        end tell
        '''
        result = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True
        )
        if result.returncode == 0:
            return f"Focused window: {title}"
        return f"Could not focus: {result.stderr.strip()}"

    def list_windows(self) -> list[str]:
        script = '''
        tell application "System Events"
            set winList to {}
            repeat with proc in (every process whose background only is false)
                set end of winList to (name of proc as text)
            end repeat
            return winList
        end tell
        '''
        result = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True
        )
        if result.stdout.strip():
            return [w.strip() for w in result.stdout.strip().split(",")]
        return []

    def move_to_trash(self, path: str) -> bool:
        abs_path = str(Path(path).resolve())
        script = f'''
        tell application "Finder"
            delete POSIX file "{abs_path}"
        end tell
        '''
        r = subprocess.run(["osascript", "-e", script], capture_output=True)
        return r.returncode == 0


class WindowsAdapter(OSAdapter):
    platform_name = "windows"

    def open_app(self, app_name: str) -> str:
        try:
            subprocess.Popen(
                ["cmd", "/c", "start", "", app_name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return f"Launched {app_name}"
        except Exception as e:
            return f"Failed: {e}"

    def open_file_or_url(self, target: str) -> str:
        try:
            subprocess.Popen(
                ["cmd", "/c", "start", "", target],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return f"Opened {target}"
        except Exception as e:
            return f"Failed: {e}"

    def focus_window(self, title: str) -> str:
        script = f'''
        Add-Type @"
        using System;
        using System.Runtime.InteropServices;
        public class Win32 {{
            [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        }}
"@
        $proc = Get-Process | Where-Object {{$_.MainWindowTitle -like "*{title}*"}} | Select-Object -First 1
        if ($proc) {{ [Win32]::SetForegroundWindow($proc.MainWindowHandle) }}
        '''
        result = subprocess.run(
            ["powershell", "-Command", script], capture_output=True, text=True
        )
        return f"Attempted to focus: {title}"

    def list_windows(self) -> list[str]:
        script = 'Get-Process | Where-Object {$_.MainWindowTitle} | Select-Object -ExpandProperty MainWindowTitle'
        result = subprocess.run(
            ["powershell", "-Command", script], capture_output=True, text=True
        )
        if result.stdout.strip():
            return result.stdout.strip().split("\n")
        return []

    def move_to_trash(self, path: str) -> bool:
        abs_path = str(Path(path).resolve())
        script = f'''
        Add-Type -AssemblyName Microsoft.VisualBasic
        [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile(
            '{abs_path}',
            'UIOption.OnlyErrorDialogs',
            'RecycleOption.SendToRecycleBin'
        )
        '''
        r = subprocess.run(["powershell", "-Command", script], capture_output=True)
        return r.returncode == 0


def get_adapter() -> OSAdapter:
    """Return the appropriate adapter for the current platform."""
    system = platform.system().lower()
    if system == "darwin":
        return MacOSAdapter()
    elif system == "windows":
        return WindowsAdapter()
    else:
        return LinuxAdapter()
