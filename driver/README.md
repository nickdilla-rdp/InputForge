# InputForge Pad — собственный драйвер (0.1.0, эксперимент)

Это **не релиз**. Исходные файлы драйвера ядра Windows на C/KMDF и клиент Python,
без ViGEmBus, HidHide и заимствованных идентификаторов Xbox/Sony. Используется
системный Virtual HID Framework (VHF), уже входящий в Windows. Код не
перехватывает ввод и не скрывает физические устройства.

## Текущий этап

- Один независимый виртуальный HID-геймпад (16 кнопок, крестовина, два стика,
  независимые аналоговые триггеры), с явным запуском/остановкой.
- Версионированный протокол IOCTL, фиксированные размеры, проверка полей,
  буферизованный обмен, один владелец сессии, ACL локальных интерактивных пользователей.
- Нейтрализация и удаление устройства при закрытии сессии; watchdog отправляет
  нейтраль, если отчёты перестали поступать примерно на секунду.
- Клиент `inputforge/native_pad.py` с send/close, пригодный для VirtualEngine,
  и тесты кодирования/передачи. Не подключён к обычным игровым профилям.
- CI проверяет протокол и компилирует драйвер, не устанавливает и не распространяет SYS.

**Ограничения:** HID/DirectInput, не Xbox 360/XInput. Игры, принимающие только XInput,
могут не увидеть этот выход. Не реализованы эмуляция DS4, вибрация, несколько
виртуальных устройств, интеграция с пользовательским интерфейсом/установщиком,
автоматическое выключение физического контроллера. Совместимость с реальными
играми, PnP, сон/пробуждение и безопасность драйвера ещё не проверены.

## Следующие этапы до выпуска

1. Собрать с официальным WDK x64, проверить предупреждения и INF, выполнить
   статический анализ / CodeQL для драйверов.
2. Изолированная Windows 10/11 VM: тестировать создание/удаление, передачу всех
   элементов управления, удержание, завершение приложения, ошибочные IOCTL,
   параллельный доступ, отключение устройства, сон/пробуждение и Driver Verifier.
3. Исследовать официальную спецификацию XInputHID/XUSB. Не выдавать HID за Xbox:
   проверка XInputGetState, DirectInput, GameInput и игр на реальной Windows.
4. Реальный GUI-бэкенд, тесты исключения собственного устройства из входов,
   миграция профилей, безопасное управление PnP и установка/удаление.
5. Microsoft Hardware Developer Program: EV-сертификат издателя, требуемые
   тесты WHCP/HLK и подпись Microsoft. Публичный релиз только с корректной
   подписью, проверкой HVCI/Secure Boot и антивирусным контролем.

Приложение и пользовательские профили остаются бесплатными. Не отключать
Secure Boot, проверку подписей, изоляцию ядра или антивирус ради установки.
Не публиковать неподписанный драйвер как готовый установщик.

## Сборка для разработчиков (без установки)

WDK/SDK 10.0.26100.2454, MSBuild Visual Studio 2022 x64. Из каталога driver:
```powershell
nuget restore packages.config -PackagesDirectory packages -NonInteractive -Source https://api.nuget.org/v3/index.json
msbuild InputForgePad.vcxproj /t:Build /p:Configuration=Release /p:Platform=x64 /p:SignMode=Off
```

Протокол: `protocol.h`, формат HID: `descriptor.h`, ядро: `pad.c`, INF:
`InputForgePad.inf`. Основная ветка и выпуск не изменены.

Документация:
- [Microsoft: Virtual HID Framework](https://learn.microsoft.com/en-us/windows-hardware/drivers/hid/virtual-hid-framework--vhf-)
- [Microsoft: XInput и DirectInput](https://learn.microsoft.com/en-us/windows/win32/xinput/directinput-and-xusb-devices)
- [Microsoft: требования подписи ядра](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-)
