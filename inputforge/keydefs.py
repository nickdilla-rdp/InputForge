"""Каталог клавиш Win32. Имена стабильны для совместимости профилей."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Key:
    code: int
    cap: str
    title: str
    group: str
    extended: bool = False

KEY_DEFS = {}
def put(name,code,cap,title,group,extended=False):
    KEY_DEFS[name]=Key(code,cap,title,group,extended)

for n in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    ru="ФИСВУАПРШОЛДЬТЩЗЙКЫЕГМЦЧНЯ"[ord(n)-65]
    put(n,ord(n),n,n+" / "+ru,"Клавиатура")
for n in "0123456789":put(n,ord(n),n,n,"Клавиатура")
for i in range(1,25):put(f"F{i}",111+i,f"F{i}",f"F{i}","Клавиатура" if i<=12 else "Дополнительные")
for name,code,cap,title in (
 ("Esc",0x1b,"Esc","Escape"),("Tab",9,"Tab","Табуляция"),("Backspace",8,"⌫","Backspace"),
 ("Enter",13,"Enter","Ввод"),("Space",32,"Space","Пробел"),("CapsLock",0x14,"Caps","Caps Lock"),
 ("Shift",0xa0,"Shift","Левый Shift"),("Ctrl",0xa2,"Ctrl","Левый Ctrl"),("Alt",0xa4,"Alt","Левый Alt"),
 ("RShift",0xa1,"Shift R","Правый Shift"),("RCtrl",0xa3,"Ctrl R","Правый Ctrl"),("RAlt",0xa5,"Alt Gr","Правый Alt"),
 ("Win",0x5b,"⊞","Левая Win"),("RWin",0x5c,"⊞ R","Правая Win"),("Menu",0x5d,"☰","Контекстное меню"),
 ("Semicolon",0xba,"; :","; : / Ж"),("Equal",0xbb,"= +","= +"),("Comma",0xbc,", < ",", / Б"),
 ("Minus",0xbd,"- _","- _"),("Period",0xbe,". >",". / Ю"),("Slash",0xbf,"/ ?","/ ?"),
 ("Grave",0xc0,"` ~","` ~ / Ё"),("LBracket",0xdb,"[ {","[ / Х"),("Backslash",0xdc,"\\ |","\\ |"),
 ("RBracket",0xdd,"] }","] / Ъ"),("Quote",0xde,"' \"","' / Э"),("Oem102",0xe2,"< >","Дополнительная ISO-клавиша"),
 ):put(name,code,cap,title,"Клавиатура", name in ("RCtrl","RAlt","Win","RWin","Menu"))
for name,code,cap,title,ext in (
 ("PrintScreen",0x2c,"PrtSc","Снимок экрана",True),("ScrollLock",0x91,"ScrLk","Scroll Lock",False),
 ("Pause",0x13,"Pause","Pause / Break",False),("Insert",0x2d,"Ins","Insert",True),("Delete",0x2e,"Del","Delete",True),
 ("Home",0x24,"Home","Home",True),("End",0x23,"End","End",True),("PageUp",0x21,"PgUp","Page Up",True),
 ("PageDown",0x22,"PgDn","Page Down",True),("Up",0x26,"↑","Стрелка вверх",True),("Down",0x28,"↓","Стрелка вниз",True),
 ("Left",0x25,"←","Стрелка влево",True),("Right",0x27,"→","Стрелка вправо",True),
 ):put(name,code,cap,title,"Навигация",ext)
for i in range(10):put(f"Num{i}",0x60+i,str(i),"Num "+str(i),"Цифровой блок")
for name,code,cap,title,ext in (
 ("NumLock",0x90,"Num","Num Lock",True),("NumDivide",0x6f,"/","Num /",True),("NumMultiply",0x6a,"×","Num *",False),
 ("NumSubtract",0x6d,"−","Num −",False),("NumAdd",0x6b,"+","Num +",False),("NumDecimal",0x6e,".","Num .",False),
 ("NumEnter",0x0d,"Enter","Num Enter",True),("NumSeparator",0x6c,",","Разделитель Num",False),
 ):put(name,code,cap,title,"Цифровой блок",ext)
for name,code,cap,title in (
 ("MediaNext",0xb0,"⏭","Следующий трек"),("MediaPrevious",0xb1,"⏮","Предыдущий трек"),
 ("MediaStop",0xb2,"■","Остановить медиа"),("MediaPlayPause",0xb3,"▶Ⅱ","Воспроизведение / пауза"),
 ("VolumeMute",0xad,"🔇","Выключить звук"),("VolumeDown",0xae,"🔉−","Уменьшить громкость"),("VolumeUp",0xaf,"🔊+","Увеличить громкость"),
 ("BrowserBack",0xa6,"←","Браузер: назад"),("BrowserForward",0xa7,"→","Браузер: вперёд"),
 ("BrowserRefresh",0xa8,"↻","Обновить страницу"),("BrowserStop",0xa9,"×","Остановить загрузку"),
 ("BrowserSearch",0xaa,"⌕","Поиск браузера"),("BrowserFavorites",0xab,"★","Избранное"),("BrowserHome",0xac,"⌂","Домашняя страница"),
 ("LaunchMail",0xb4,"✉","Почта"),("LaunchMedia",0xb5,"♫","Медиаплеер"),("LaunchApp1",0xb6,"App 1","Приложение 1"),("LaunchApp2",0xb7,"App 2","Приложение 2"),
 ("Sleep",0x5f,"☾","Спящий режим"),
 ):put(name,code,cap,title,"Медиа и система",True)
for name,code,cap,title in (
 ("Cancel",0x03,"Break","Ctrl+Break"),("Clear",0x0c,"Clear","Clear"),("Select",0x29,"Sel","Select"),("Print",0x2a,"Print","Print"),
 ("Execute",0x2b,"Exec","Execute"),("Help",0x2f,"Help","Help"),("Kana",0x15,"Kana","Kana / Hangul"),("ImeOn",0x16,"IME","IME On"),
 ("Junja",0x17,"Junja","Junja"),("Final",0x18,"Final","Final"),("Hanja",0x19,"Hanja","Hanja / Kanji"),("ImeOff",0x1a,"IME","IME Off"),
 ("Convert",0x1c,"変換","IME Convert"),("NonConvert",0x1d,"無変換","IME Non-convert"),("Accept",0x1e,"Accept","IME Accept"),
 ("ModeChange",0x1f,"Mode","IME Mode Change"),("Oem8",0xdf,"OEM 8","OEM 8"),
 ("Attn",0xf6,"Attn","Attention"),("CrSel",0xf7,"CrSel","Cursor selection"),("ExSel",0xf8,"ExSel","Extend selection"),
 ("EraseEof",0xf9,"Erase","Erase EOF"),("Play",0xfa,"Play","Play"),("Zoom",0xfb,"Zoom","Zoom"),
 ("Pa1",0xfd,"PA1","PA1"),("OemClear",0xfe,"Clear","OEM Clear"),
 ):put(name,code,cap,title,"Дополнительные")
MOUSE = {
 "Mouse1":("ЛКМ","Левая кнопка мыши"),"Mouse2":("ПКМ","Правая кнопка мыши"),"Mouse3":("СКМ","Средняя кнопка мыши"),
 "Mouse4":("X1","Боковая кнопка 1"),"Mouse5":("X2","Боковая кнопка 2"),
 "WheelUp":("↑","Колесо вверх"),"WheelDown":("↓","Колесо вниз"),"WheelLeft":("←","Колесо влево"),"WheelRight":("→","Колесо вправо"),
}
KEYS={name:key.code for name,key in KEY_DEFS.items()}
TARGETS=tuple(KEYS)+tuple(MOUSE)
MODIFIERS={"Ctrl","Shift","Alt","RCtrl","RShift","RAlt","Win","RWin"}
GROUPS=("Клавиатура","Навигация","Цифровой блок","Медиа и система","Мышь","Дополнительные")
def cap(key):return KEY_DEFS[key].cap if key in KEY_DEFS else MOUSE[key][0]
def title(key):return KEY_DEFS[key].title if key in KEY_DEFS else MOUSE[key][1]
def group(key):return KEY_DEFS[key].group if key in KEY_DEFS else "Мышь"
def native_key(vk, scan=0, extended=False):
    if vk==0x10:return "RShift" if scan&0xff==0x36 else "Shift"
    if vk==0x11:return "RCtrl" if extended else "Ctrl"
    if vk==0x12:return "RAlt" if extended else "Alt"
    if vk==0x0d:return "NumEnter" if extended else "Enter"
    return next((k for k,v in KEY_DEFS.items() if v.code==vk),None)
