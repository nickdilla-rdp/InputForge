"""Библиотека локальных профилей с сохранением совместимости profile.json."""
import json
import uuid
from pathlib import Path
from .core import Profile

class Library:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.index = self.directory / "profiles.json"
        self.legacy = self.directory / "profile.json"
        self.items = {}
        self.active = ""
        if self.index.exists():
            data = json.loads(self.index.read_text(encoding="utf-8"))
            for key in data["ids"]:
                if uuid.UUID(key).hex != key:
                    raise ValueError("Недопустимый идентификатор профиля")
                self.items[key] = Profile.load(self.directory / "profiles" / (key + ".json"))
            self.active = data["active"]
            if self.active not in self.items:
                raise ValueError("Активный профиль отсутствует")
        else:
            self.items[uuid.uuid4().hex] = Profile.load(self.legacy) if self.legacy.exists() else Profile.default()
            self.active = next(iter(self.items))
    def flush(self):
        for key, profile in self.items.items():
            profile.save(self.directory / "profiles" / (key + ".json"))
        self.items[self.active].save(self.legacy)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ids":list(self.items), "active":self.active}), encoding="utf-8")
        tmp.replace(self.index)
    def add(self, profile):
        profile.validate()
        key = uuid.uuid4().hex
        self.items[key] = profile
        self.active = key
        self.flush()
        return key
    def remove(self, key):
        if len(self.items) < 2:
            raise ValueError("Нельзя удалить последний профиль")
        del self.items[key]
        if self.active == key:
            self.active = next(iter(self.items))
        self.flush()
        (self.directory / "profiles" / (key + ".json")).unlink(missing_ok=True)
