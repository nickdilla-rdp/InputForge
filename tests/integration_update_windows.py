"""CI: реальное обновление предыдущего официального релиза в новом каталоге."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from inputforge import __version__, updater

def run():
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS")!="true" or sys.platform!="win32":
        raise RuntimeError("Интеграционная проверка предназначена только для Windows CI.")
    releases=json.loads(subprocess.check_output(["gh","api",f"repos/{updater.REPO}/releases?per_page=30"],timeout=30))
    version=updater.version_tuple(__version__)
    old_releases=[]
    for release in releases:
        try:
            v=updater.version_tuple(release.get("tag_name",""))
            if (0,3,0)<=v<version:old_releases.append(release)
        except ValueError:pass
    old=updater.select_update(old_releases,"0.2.9",True)
    new=updater.select_update(releases,old.tag,True) if old else None
    if not old or not new or updater.version_tuple(new.tag)!=version:
        print("Нет пары релизов для проверки установленного обновления.");return
    old_file,_=updater.download(old)
    new_file,new_sha=updater.download(new)
    new_exe=updater.select_update(releases,old.tag,False)
    expected=updater.checksum_for(updater.fetch_small(new_exe.checksums_url,64*1024),"InputForge.exe")
    with tempfile.TemporaryDirectory(prefix="InputForge-ci-",ignore_cleanup_errors=True) as tmp:
        base=Path(tmp).resolve();target=base/"Проверка обновления";exe=target/"InputForge.exe"
        env={**os.environ,"LOCALAPPDATA":str(base/"appdata")}
        profile=Path(env["LOCALAPPDATA"])/"InputForge"/"profile.json"
        from inputforge.core import Profile
        p=Profile.default();p.name="Тест сохранения профиля";p.save(profile);before=profile.read_bytes()
        subprocess.run([str(old_file),"/SP-","/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/NOICONS",f"/DIR={target}","/LANG=russian"],env=env,check=True,timeout=120)
        assert exe.is_file() and updater.installed_at(exe)
        assert updater.file_sha(exe)!=expected
        helper=new_file.parent/"update-worker.exe";shutil.copy2(exe,helper)
        config=new_file.parent/"update.json"
        done=subprocess.Popen(["cmd.exe","/d","/c","exit","0"]);done.wait()
        config.write_text(json.dumps({"target":str(exe),"payload":str(new_file),"sha256":new_sha,
                                      "pid":done.pid,"installed":True,"tag":new.tag}),encoding="utf-8")
        try:
            subprocess.run([str(helper),"--apply-update",str(config)],env={**env,"PYINSTALLER_RESET_ENVIRONMENT":"1"},check=True,timeout=180)
            assert updater.file_sha(exe)==expected,"Установленный EXE не соответствует новой версии."
            assert profile.read_bytes()==before,"Профиль изменился при обновлении."
            assert updater.installed_at(exe)
            print(f"Успешное обновление {old.tag} → {new.tag} в выбранной папке, профиль сохранён.")
        finally:
            # Останавливаем только приложение этой тестовой установки на изолированном CI.
            ps="$p=$env:IF_UPDATE_EXE; Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq $p -or ($_.Name -eq 'InputForge.exe' -and $_.CommandLine -like ('*'+$p+'*')) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
            for _ in range(3):
                subprocess.run(["powershell.exe","-NoProfile","-Command",ps],env={**env,"IF_UPDATE_EXE":str(exe)},check=False)
                time.sleep(1)
            uninstaller=next(target.glob("unins*.exe"),None)
            if uninstaller:subprocess.run([str(uninstaller),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART"],env=env,check=False,timeout=90)
    shutil.rmtree(old_file.parent,ignore_errors=True);shutil.rmtree(new_file.parent,ignore_errors=True)

if __name__=="__main__":run()
