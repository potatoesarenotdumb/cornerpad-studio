import sys
from src.single_instance import SingleInstanceGuard
from src.ui import CornerPadApp


if __name__ == "__main__":
    guard = SingleInstanceGuard()
    if not guard.acquire():
        guard.focus_existing_window()
        sys.exit(0)
    try:
        app = CornerPadApp()
        app.run()
    finally:
        guard.release()
