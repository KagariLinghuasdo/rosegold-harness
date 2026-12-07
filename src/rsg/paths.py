import os
import sys
from pathlib import Path

# The process entry point imports this module before changing directories.
_START_DIRECTORY = Path.cwd()


def data_dir() -> Path:
    override = os.environ.get("RSG_DATA_DIR", "")
    if override.strip():
        directory = _START_DIRECTORY / override
        if not directory.is_absolute():
            raise ValueError(
                "RSG_DATA_DIR uses a different drive without a root; use an absolute path"
            )
        return directory

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    else:
        xdg_data_home = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg_data_home) if xdg_data_home else Path.home() / ".local" / "share"
    return base / "rsg"
