"""Библиотека локальных профилей с сохранением совместимости profile.json."""
import json
import uuid
from pathlib import Path
from .core import Profile
from .presets import builtins, MAIN_ID, GAME_ID

class Library:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.index = self.directory / "profiles.json"
        self.legacy = self.directory / "profile.json"
        self.items = {}
        self.active = ""
        self.builtin_version=0
        if self.index.exists():
            data = json.loads(self.index.read_text(encoding="utf-8"))
            self.builtin_version=data.get("builtin_version",0)
            for key in data["ids"]:
                if uuid.UUID(key).hex != key:
                    raise ValueError("Недопустимый идентификатор профиля")
                self.items[key] = Profile.load(self.directory / "profiles" / (key + ".json"))
            self.active = data["active"]
            if self.active not in self.items:
                raise ValueError("Активный профиль отсутствует")
        else:
            if self.legacy.exists():
                self.items[uuid.uuid4().hex]=Profile.load(self.legacy)
                self.active=next(iter(self.items))
        if self.builtin_version<1:
            old=self.items.get(self.active)
            self.items.update({k:p for k,p in builtins().items() if k not in self.items})
            # Новая установка или неизменённый прежний заводской профиль.
            if old is None or old==Profile.default():self.active=MAIN_ID
            self.builtin_version=1
            self.flush()
        if self.builtin_version<2:
            # Исправляем перенесённую из экспорта инверсию только у встроенного режима.
            # Остальные настройки, копии и удалённые профили не трогаем.
            if MAIN_ID in self.items and self.items[MAIN_ID].output_mode=="keyboard":
                self.items[MAIN_ID].invert_y=False
            self.builtin_version=2
            self.flush()
    def flush(self):
        for key, profile in self.items.items():
            profile.save(self.directory / "profiles" / (key + ".json"))
        self.items[self.active].save(self.legacy)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ids":list(self.items), "active":self.active, "builtin_version":self.builtin_version}), encoding="utf-8")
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
