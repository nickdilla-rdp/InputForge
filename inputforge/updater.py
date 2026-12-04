"""Обновления только из официального репозитория InputForge."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler
from urllib.error import URLError, HTTPError

REPO = "nickdilla-rdp/InputForge"
RELEASES = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
         "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
MAX_BINARY = 300 * 1024 * 1024
APP_ID = "{C1D3683E-A845-47F7-A16D-8191B01FE0C1}_is1"

def version_tuple(value):
    m = re.fullmatch(r"v?(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})", str(value))
    if not m:
        raise ValueError("Некорректный номер версии.")
    return tuple(map(int, m.groups()))

def asset_url(tag, name):
    return f"https://github.com/{REPO}/releases/download/{tag}/{name}"

def validate_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise ValueError("Недопустимый адрес обновления.")
    return url

class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def tls_contexts():
    """Windows CryptoAPI (включая корпоративные корни), затем независимые корни Mozilla.
    Оба пути требуют подлинного сертификата и совпадения имени сервера.
    """
    if sys.platform=="win32":
        import truststore
        yield truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        import certifi
        yield ssl.create_default_context(cafile=certifi.where())
    else:
        yield ssl.create_default_context()

def open_url(url):
    validate_url(url)
    req = Request(url, headers={"User-Agent":"InputForge-Updater", "Accept":"application/vnd.github+json" if url.startswith("https://api.github.com/") else "application/octet-stream"})
    error=None
    for context in tls_contexts():
        try:
            response=build_opener(OfficialRedirect(),HTTPSHandler(context=context)).open(req,timeout=25)
        except URLError as exc:
            if isinstance(exc.reason,ssl.SSLCertVerificationError):
                error=exc
                continue
            raise
        try:validate_url(response.geturl())
        except ValueError:
            response.close()
            raise
        return response
    raise error or OSError("Не удалось установить защищённое соединение.")

def explain_error(exc):
    if isinstance(exc,URLError) and isinstance(exc.reason,ssl.SSLCertVerificationError):
        return ("Не удалось подтвердить сертификат GitHub. Соединение остановлено для вашей безопасности. "
                "Проверьте дату и время Windows, обновления системы и настройки прокси. "
                "Можно открыть официальный сайт релизов в браузере.")
    if isinstance(exc,HTTPError) and exc.code in (403,429):
        return "GitHub временно ограничил запросы. Попробуйте позже или откройте страницу релизов."
    return str(exc)

def network_test():
    # Реальные запросы через тот же TLS-стек, что использует интерфейс.
    # Известный ранее опубликованный файл также проверяет перенаправление на CDN.
    checksum_for(fetch_small(asset_url("v0.4.0","SHA256SUMS.txt"),64*1024),"InputForge.exe")
    try:check("0.0.0",True)
    except HTTPError as exc:
        if exc.code not in (403,429):raise
    return "HTTPS-проверка GitHub и CDN пройдена"

def fetch_small(url, limit):
    with open_url(url) as r:
        content = r.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Ответ сервера слишком большой.")
    return content

@dataclass(frozen=True)
class Update:
    tag: str
    name: str
    url: str
    checksums_url: str
    size: int
    digest: str = ""

def select_update(releases, current, installed):
    """Выбирает новейшую опубликованную версию с подходящими файлами."""
    now = version_tuple(current)
    candidates = []
    if not isinstance(releases, list):
        raise ValueError("Некорректный ответ сервера обновлений.")
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is not False:
            continue
        tag = release.get("tag_name", "")
        try:
            version = version_tuple(tag)
        except ValueError:
            continue
        if tag != "v" + ".".join(map(str, version)) or version <= now:
            continue
        name = f"InputForge-Setup-{tag[1:]}-x64.exe" if installed else "InputForge.exe"
        assets = release.get("assets", [])
        if not isinstance(assets, list):
            continue
        by_name = {a.get("name"):a for a in assets if isinstance(a, dict) and isinstance(a.get("name"), str)}
        binary, sums = by_name.get(name), by_name.get("SHA256SUMS.txt")
        if not binary or not sums or binary.get("state") != "uploaded" or sums.get("state") != "uploaded":
            continue
        url, checksum = asset_url(tag, name), asset_url(tag, "SHA256SUMS.txt")
        if binary.get("browser_download_url") != url or sums.get("browser_download_url") != checksum:
            continue
        size = binary.get("size")
        if type(size) is not int or not 0 < size <= MAX_BINARY:
            continue
        digest = binary.get("digest") or ""
        if digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            continue
        candidates.append((version, Update(tag, name, url, checksum, size, digest.removeprefix("sha256:"))))
    return max(candidates,key=lambda x:x[0])[1] if candidates else None

def check(current, installed):
    return select_update(json.loads(fetch_small(RELEASES, 3*1024*1024)), current, installed)

def checksum_for(data, filename):
    matches=[]
    for line in data.decode("ascii").splitlines():
        m=re.fullmatch(r"([a-fA-F0-9]{64}) [ *](.+)",line)
        if m and m.group(2)==filename:
            matches.append(m.group(1).lower())
    if len(matches)!=1:
        raise ValueError("Файл контрольных сумм некорректен.")
    return matches[0]

def file_sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def download(update, progress=lambda _: None):
    expected = checksum_for(fetch_small(update.checksums_url, 64*1024), update.name)
    if update.digest and update.digest != expected:
        raise ValueError("Контрольные суммы GitHub и релиза не совпадают.")
    folder=Path(tempfile.mkdtemp(prefix="InputForge-update-"))
    path=folder / update.name
    try:
        h=hashlib.sha256(); total=0
        with open_url(update.url) as r, path.open("xb") as f:
            while chunk:=r.read(256*1024):
                total+=len(chunk)
                if total>update.size or total>MAX_BINARY:
                    raise ValueError("Размер файла превышает заявленный.")
                h.update(chunk); f.write(chunk); progress(int(total*100/update.size))
        if total!=update.size or h.hexdigest()!=expected:
            raise ValueError("Скачанный файл не прошёл проверку SHA-256.")
        return path, expected
    except BaseException:
        shutil.rmtree(folder,ignore_errors=True)
        raise

def installed_at(exe):
    """Подтверждает установку по записи Inno Setup текущего пользователя."""
    if sys.platform!="win32": return False
    import winreg
    key=rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
    for flags in (winreg.KEY_READ | winreg.KEY_WOW64_64KEY,winreg.KEY_READ):
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,key,0,flags) as k:
                    value,_=winreg.QueryValueEx(k,"InstallLocation")
                if Path(value).resolve()==Path(exe).resolve().parent:return True
            except OSError:continue
    return False

def can_apply():
    return sys.platform=="win32" and getattr(sys,"frozen",False) and Path(sys.executable).name.lower()=="inputforge.exe"

def independent_env():
    return {**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"}

def start_apply(path, expected, update, installed):
    """Запускает отдельную копию приложения для замены после завершения родителя."""
    if not can_apply():raise OSError("Обновление доступно в собранной Windows-версии.")
    path=Path(path).resolve(); exe=Path(sys.executable).resolve()
    if path.name!=update.name or file_sha(path)!=expected:
        raise ValueError("Повторная проверка файла обновления не пройдена.")
    if installed != installed_at(exe):
        raise ValueError("Тип установки изменился.")
    if installed and not re.fullmatch(r"InputForge-Setup-(\d+\.\d+\.\d+)-x64.exe",path.name):
        raise ValueError("Неверное название установщика.")
    helper=path.parent/"update-worker.exe";shutil.copy2(exe,helper)
    config=path.parent/"update.json"
    config.write_text(json.dumps({"target":str(exe),"payload":str(path),"sha256":expected,
                                  "pid":os.getpid(),"installed":installed,"tag":update.tag}),encoding="utf-8")
    subprocess.Popen([str(helper),"--apply-update",str(config)],env=independent_env(),close_fds=True)

def wait_for_exit(pid):
    import ctypes as c
    kernel=c.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=[c.c_uint32,c.c_int,c.c_uint32];kernel.OpenProcess.restype=c.c_void_p
    kernel.WaitForSingleObject.argtypes=[c.c_void_p,c.c_uint32];kernel.WaitForSingleObject.restype=c.c_uint32
    kernel.CloseHandle.argtypes=[c.c_void_p]
    handle=kernel.OpenProcess(0x00100000,False,pid)
    if not handle:
        if c.get_last_error()==87:return
        raise OSError("Не удалось дождаться завершения InputForge.")
    try:
        if kernel.WaitForSingleObject(handle,60000)!=0:raise OSError("InputForge не завершился вовремя.")
    finally:kernel.CloseHandle(handle)

def apply_worker(config_path):
    """Работает без повышения прав; при ошибке старая версия не удаляется."""
    from . import __version__
    config=Path(config_path).resolve()
    data=json.loads(config.read_text(encoding="utf-8"))
    target=Path(data["target"]).resolve(); payload=Path(data["payload"]).resolve()
    expected=data["sha256"]; tag=data["tag"]; installed=data["installed"]
    expected_name=f"InputForge-Setup-{tag[1:]}-x64.exe" if installed else "InputForge.exe"
    if (target.name.lower()!="inputforge.exe" or not target.is_file() or
        payload.parent!=config.parent or payload.name!=expected_name or
        version_tuple(tag)<=version_tuple(__version__) or
        not isinstance(installed,bool) or installed_at(target)!=installed or
        not re.fullmatch(r"[0-9a-f]{64}",expected) or file_sha(payload)!=expected):
        raise ValueError("Недействительные параметры обновления.")
    wait_for_exit(int(data["pid"]))
    if installed:
        result=subprocess.run([str(payload),"/SP-","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART",
                               "/NORESTARTAPPLICATIONS",f"/DIR={target.parent}","/LANG=russian"],
                              env=independent_env(),check=False)
        if result.returncode!=0:raise OSError(f"Установка завершилась с кодом {result.returncode}.")
    else:
        fd,new=tempfile.mkstemp(prefix=".inputforge-",suffix=".exe",dir=target.parent)
        os.close(fd); new=Path(new)
        try:
            shutil.copyfile(payload,new)
            if file_sha(new)!=expected:raise ValueError("Файл повреждён при копировании.")
            for attempt in range(21):
                try:os.replace(new,target);break
                except PermissionError:
                    if attempt==20:raise
                    time.sleep(.5)
        finally:new.unlink(missing_ok=True)
    if not target.is_file():raise OSError("Не найден обновлённый InputForge.")
    subprocess.Popen([str(target)],env=independent_env(),close_fds=True)
    payload.unlink(missing_ok=True);config.unlink(missing_ok=True)
