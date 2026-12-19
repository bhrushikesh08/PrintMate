import platform
from typing import Any, Optional

from app_paths import data_dir

_mutex_handle: Optional[Any] = None
_lock_file_handle: Optional[Any] = None


def acquire_single_instance() -> bool:
    global _mutex_handle, _lock_file_handle

    if platform.system() == "Windows":
        try:
            import win32api
            import win32event
            import winerror

            handle = win32event.CreateMutex(None, False, "Local\\PrintMateSingleton")
            last_err = win32api.GetLastError()
            _mutex_handle = handle
            if last_err == winerror.ERROR_ALREADY_EXISTS:
                return False
            return True
        except ImportError:
            pass

    lock_path = data_dir() / "printmate.lock"
    try:
        import fcntl

        fh = open(lock_path, "w", encoding="utf-8")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _lock_file_handle = fh
        return True
    except ImportError:
        return True
    except OSError:
        return False
