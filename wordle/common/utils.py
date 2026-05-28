# common/utils.py
import sys
from pathlib import Path

def get_resource_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]

def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]

# совместимость со старым кодом
def get_runtime_dir() -> Path:
    return get_resource_dir()