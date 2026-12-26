"""Starts the overlay together with the game.

A small process, started by Windows at sign-in when the option is on in the panel. Every few seconds it asks
Windows whether the game's window exists; it does not open or read the game.
"""
import ctypes
import json
import subprocess
import sys
import time
import winreg
from ctypes import wintypes as w
from pathlib import Path

BASE = Path(__file__).resolve().parent
RUN_KEY, RUN_NAME = r'Software\Microsoft\Windows\CurrentVersion\Run', 'RobRunOverlay'
GAME_CLASS = 'UnityWndClass'   # so a folder window called "Rob Run" does not count
u32 = ctypes.WinDLL('user32', use_last_error=True)
u32.FindWindowW.restype, u32.FindWindowW.argtypes = w.HWND, (w.LPCWSTR, w.LPCWSTR)
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
k32.CreateMutexW.restype, k32.CreateMutexW.argtypes = w.HANDLE, (w.LPVOID, w.BOOL, w.LPCWSTR)


def game_open(title):
    return bool(u32.FindWindowW(GAME_CLASS, title))


def python():
    bundled = BASE / 'python' / 'pythonw.exe'
    return str(bundled if bundled.exists() else Path(sys.executable).with_name('pythonw.exe'))


def command():
    return f'"{python()}" "{BASE / "watcher.py"}"'


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_NAME)[0] == command()
    except OSError:
        return False


def set_enabled(on):
    """Turn the option on or off for this Windows user. The running watcher notices by itself when it is off."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    if on:
        subprocess.Popen([python(), str(BASE / 'watcher.py'), '--already-open'], cwd=BASE)


def game_title():
    try:
        return json.loads((BASE / 'settings.json').read_text(encoding='utf-8-sig'))['window_title']
    except (OSError, ValueError, KeyError):
        return 'ROB RUN'


def watch(was_open, launch, is_open, still_on, pause=3):
    """Launch once each time the game appears; closing the overlay by hand does not bring it back."""
    while still_on():
        now_open = is_open()
        if now_open and not was_open:
            launch()
        was_open = now_open
        time.sleep(pause)


def main():
    mutex = k32.CreateMutexW(None, False, 'RobRunOverlayWatcher')
    if ctypes.get_last_error() == 183:
        return mutex
    watch('--already-open' in sys.argv and game_open(game_title()),
          lambda: subprocess.Popen([python(), str(BASE / 'overlay.py'), '--with-game'], cwd=BASE),
          lambda: game_open(game_title()), enabled)


if __name__ == '__main__':
    main()
