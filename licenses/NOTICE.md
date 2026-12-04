# Лицензии компонентов

InputForge: MIT, см. LICENSE. GUI использует Qt for Python (PySide6 Essentials и Shiboken6 6.8.3) и Qt 6.8.3 под LGPL-3.0, с соответствующими сторонними лицензиями Qt. Тексты LGPL и GPL входят в комплект дистрибутива.

Исходные тексты библиотек соответствующей версии, без изменений InputForge:
- https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/
- https://download.qt.io/archive/qt/6.8/6.8.3/
- https://doc.qt.io/qtforpython-6.8/licenses.html
- https://doc.qt.io/qt-6.8/licenses-used-in-qt.html

Исходный код InputForge и инструкция сборки: https://github.com/nickdilla-rdp/InputForge

Можно свободно отлаживать и изменять библиотеки Qt для использования с InputForge. Чтобы заменить библиотеку в переносимой сборке, клонируйте проект по тегу версии, установите зависимости, замените PySide6/Shiboken6 и соответствующие Qt DLL на совместимую пересобранную версию (в виртуальной среде Python), затем выполните команду PyInstaller из README. Можно также запускать приложение из исходников непосредственно с заменённой библиотекой без перепаковки. InputForge не ограничивает такое использование.

Сборочный инструмент PyInstaller имеет собственную лицензию GPL с исключением для упакованных приложений. Python — PSF License. Pillow используется только как вспомогательный инструмент сборки.

TLS: truststore 0.10.5 (MIT, https://github.com/sethmlarson/truststore), certifi 2026.11.20 (MPL-2.0, https://github.com/certifi/python-certifi).

SDL2 2.32.10 (zlib, https://github.com/libsdl-org/SDL/tree/release-2.32.10), DLL из pysdl2-dll 2.32.10 (https://pypi.org/project/pysdl2-dll/2.32.10/). Текст лицензии SDL2 — SDL2.txt.

ViGEmClient 1.21.222.0 (MIT), закреплённый исходный код: https://github.com/nefarius/ViGEmClient/tree/b66d02d57e32cc8595369c53418b843e958649b4 . Текст лицензии в сборке: ViGEmClient.txt. В полном установщике InputForge с 0.7.3 поставляется неизменённый оригинальный установщик ViGEmBus 1.22.0 (BSD-3-Clause), исходный код и лицензия: https://github.com/nefarius/ViGEmBus/tree/v1.22.0 . Текст лицензии ViGEmBus.txt включается при сборке установщика; исходный EXE имеет SHA-256 89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a. В переносимой версии драйвер не поставляется.
