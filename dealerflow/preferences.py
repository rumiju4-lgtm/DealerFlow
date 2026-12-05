import json
import os
from pathlib import Path
from uuid import uuid4


def config_dir():
    root = Path(os.getenv("LOCALAPPDATA", str(Path.home() / ".config"))) / "DealerFlow"
    return Path(os.getenv("DEALERFLOW_CONFIG_DIR", str(root)))


def load_environment():
    env_file = Path(".env")
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and key.startswith("DEALERFLOW_") and key.replace("_", "").isalnum():
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            os.environ.setdefault(key, value)


class Preferences:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else config_dir()
        self.path = self.directory / "preferences.json"
        try:
            self.values = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self.values, dict):
                self.values = {}
        except (FileNotFoundError, json.JSONDecodeError):
            self.values = {}

    def get(self, key, default=None):
        return self.values.get(key, default)

    def save(self, **values):
        self.values.update(values)
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = self.directory / f"preferences-{uuid4().hex}.tmp"
        temporary.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)
