from pathlib import Path

from PySide6.QtGui import QFontDatabase


_registered = False


def load_fonts():
    global _registered
    if _registered:
        return
    assets = Path(__file__).with_name("fonts")
    for name in ("NotoSans.ttf","NotoSansBengali.ttf"):
        filename = assets / name
        if filename.exists():
            QFontDatabase.addApplicationFont(str(filename))
    _registered = True
