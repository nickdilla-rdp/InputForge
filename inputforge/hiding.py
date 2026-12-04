"""Необязательное скрытие игровых HID через официальный HidHideCLI.

Не устанавливает драйвер, не меняет инверсию списка и не затрагивает
неигровые устройства. Сохраняет журнал только собственных изменений.
"""
from pathlib import Path
import json
import os
import re
import subprocess
import sys

DOCS="https://docs.nefarius.at/projects/HidHide/"
def find_cli():
    for root in dict.fromkeys(os.environ.get(x,"") for x in ("ProgramW6432","ProgramFiles")):
        if not root:continue
        base=Path(root)/"Nefarius Software Solutions"/"HidHide"
        for p in (base/"HidHideCLI.exe",base/"x64"/"HidHideCLI.exe"):
            if p.is_file():return p
    return None

def decode(raw):
    if raw.startswith((b"\xff\xfe",b"\xfe\xff")):return raw.decode("utf-16")
    if raw[:120].count(b"\x00")>10:return raw.decode("utf-16-le")
    try:return raw.decode("utf-8-sig")
    except UnicodeDecodeError:return raw.decode("mbcs" if sys.platform=="win32" else "latin1")

def run_cli(*args):
    cli=find_cli()
    if cli is None:raise OSError("HidHideCLI не найден. Установите HidHide самостоятельно из официального источника.")
    try:
        result=subprocess.run([str(cli),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),check=False)
    except subprocess.TimeoutExpired as exc:raise OSError("HidHide не ответил. Закройте его конфигуратор.") from exc
    if result.returncode or result.stderr.strip():raise OSError("Ошибка HidHide: "+decode(result.stderr or result.stdout)[:500])
    return decode(result.stdout)

def parse_snapshot(text):
    def items(prefix):return {m.group(1) for m in re.finditer(r'^--'+prefix+r'\s+"([^"\r\n]+)"\s*$',text,re.M)}
    lines={line.strip() for line in text.splitlines()}
    if len(lines&{"--cloak-on","--cloak-off"})!=1 or len(lines&{"--inv-on","--inv-off"})!=1:raise OSError("Нераспознанный ответ HidHide")
    return {"cloak":"--cloak-on" in lines,"inverse":"--inv-on" in lines,"devices":items("dev-hide"),"apps":items("app-reg")}

def inventory(text):
    data=json.loads(text.strip());out={}
    if not isinstance(data,list):raise ValueError("Некорректный список устройств HidHide")
    for container in data:
        if not isinstance(container,dict):continue
        for device in container.get("devices",[]):
            if not isinstance(device,dict):continue
            path=device.get("deviceInstancePath","")
            if device.get("present") and device.get("gamingDevice") and isinstance(path,str) and path.upper().startswith("HID\\") and len(path)<512:
                name=container.get("friendlyName") or device.get("description") or path
                out[path]=str(name)
    return out

def same_path(a,b):return a.casefold()==b.casefold()
def contains(items,value):return any(same_path(s,value) for s in items)

class Hiding:
    def __init__(self,directory,runner=run_cli,executable=None):
        self.path=Path(directory)/"hidhide-session.json";self.run=runner;self.exe=str(executable or sys.executable)
    def snapshot(self):return parse_snapshot(self.run("--cloak-state","--inv-state","--dev-list","--app-list"))
    def devices(self):return inventory(self.run("--dev-gaming"))
    def activate(self,device):
        if self.path.exists():raise OSError("Сначала восстановите предыдущий сеанс скрытия.")
        if device not in self.devices():raise OSError("Выбранное игровое HID-устройство не найдено.")
        snap=self.snapshot()
        if snap["inverse"]:raise OSError("HidHide использует обратный режим; InputForge не изменяет его автоматически.")
        if not snap["cloak"] and snap["devices"]:raise OSError("У HidHide есть отключённый список других устройств. Настройте его вручную — InputForge не будет включать весь список.")
        record={"device":device,"added_device":not contains(snap["devices"],device),"added_app":not contains(snap["apps"],self.exe),"original_cloak":snap["cloak"],"exe":self.exe}
        self.path.parent.mkdir(parents=True,exist_ok=True);tmp=self.path.with_suffix(".tmp");tmp.write_text(json.dumps(record,ensure_ascii=False),encoding="utf-8");tmp.replace(self.path)
        args=[]
        if record["added_app"]:args+=["--app-reg",self.exe]
        if record["added_device"]:args+=["--dev-hide",device]
        if not snap["cloak"]:args+=["--cloak-on"]
        try:
            if args:self.run(*args)
            after=self.snapshot()
            if not after["cloak"] or not contains(after["apps"],self.exe) or not contains(after["devices"],device):raise OSError("HidHide не подтвердил применение настроек.")
        except BaseException:
            try:self.restore()
            except OSError:pass
            raise
    def restore(self):
        if not self.path.exists():return False
        record=json.loads(self.path.read_text(encoding="utf-8"));device=record["device"];exe=record["exe"]
        if not isinstance(device,str) or not device.upper().startswith("HID\\") or not isinstance(exe,str) or not same_path(exe,self.exe) or any(type(record.get(k))!=bool for k in ("added_device","added_app","original_cloak")):raise OSError("Журнал скрытия требует ручного восстановления через HidHide.")
        snap=self.snapshot();args=[]
        if record["added_device"] and contains(snap["devices"],device):args+=["--dev-unhide",device]
        remaining={d for d in snap["devices"] if not (record["added_device"] and same_path(d,device))}
        if not record["original_cloak"] and not remaining and snap["cloak"] and not snap["inverse"]:args+=["--cloak-off"]
        if record["added_app"] and contains(snap["apps"],exe) and not snap["inverse"]:args+=["--app-unreg",exe]
        if args:self.run(*args)
        after=self.snapshot()
        if record["added_device"] and contains(after["devices"],device):raise OSError("Не удалось восстановить исходный контроллер.")
        self.path.unlink();return True
