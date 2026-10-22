"""Resolve the user's Downloads Known Folder without assuming a profile path."""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path


def downloads_known_folder():
    if os.name != "nt":
        return None
    import ctypes
    # FOLDERID_Downloads; Windows handles relocation and localized folder names.
    identifier = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("374de290-123f-4565-9164-39c4925e467b").bytes_le)
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                          ctypes.POINTER(ctypes.c_void_p)]
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    memory = ctypes.c_void_p()
    if shell.SHGetKnownFolderPath(ctypes.byref(identifier), 0, None, ctypes.byref(memory)) != 0:
        return None
    try:
        return Path(ctypes.wstring_at(memory))
    finally:
        allocator = ctypes.WinDLL("ole32")
        allocator.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        allocator.CoTaskMemFree(memory)


def suggested_destination(workspace):
    """No writes or folder creation until the user confirms export."""
    try:
        base = downloads_known_folder()
    except (OSError, ValueError):
        base = None
    if base and base.is_absolute() and base.is_dir() and os.access(base, os.W_OK):
        notice = "A new folder in your Windows Downloads folder is suggested."
    else:
        base = Path(workspace) / "exports"
        notice = "Downloads is unavailable; a new folder in this session's exports folder is suggested. You can choose another destination."
    return base / ("C1-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]), notice


def open_export_path(path):
    """Called only by a user's Open button, using an actual verified export path."""
    path = Path(path).resolve(strict=True)
    if os.name == "nt":
        os.startfile(str(path))
    else:
        import webbrowser
        webbrowser.open(path.as_uri())
