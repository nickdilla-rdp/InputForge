"""Визуальный выбор и запись одновременного сочетания."""
from PySide6.QtCore import Qt, QRectF, QPointF, QSize, QEvent
from PySide6.QtGui import QColor,QFont,QIcon,QPainter,QPen,QPixmap,QPolygonF
from PySide6.QtWidgets import (QApplication,QDialog,QFrame,QGridLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QScrollArea,QToolButton,QVBoxLayout,QWidget,QSizePolicy)
from .keydefs import TARGETS,GROUPS,KEY_DEFS,MOUSE,cap,title,group,native_key

ACCENT="#79e6ce"; INK="#d8ece8"; BORDER="#526562"
KEY_ROWS=[
    ["Esc"]+[f"F{i}" for i in range(1,13)],
    ["Grave"]+list("1234567890")+["Minus","Equal","Backspace"],
    ["Tab"]+list("QWERTYUIOP")+["LBracket","RBracket","Backslash"],
    ["CapsLock"]+list("ASDFGHJKL")+["Semicolon","Quote","Enter"],
    ["Shift"]+list("ZXCVBNM")+["Comma","Period","Slash","RShift"],
    ["Ctrl","Win","Alt","Space","RAlt","RWin","Menu","RCtrl"],
    ["Oem102"],
]
NUM_ROWS=[["NumLock","NumDivide","NumMultiply","NumSubtract"],["Num7","Num8","Num9","NumAdd"],
          ["Num4","Num5","Num6","NumSeparator"],["Num1","Num2","Num3","NumEnter"],["Num0","NumDecimal"]]
NAV_ROWS=[["PrintScreen","ScrollLock","Pause"],["Insert","Home","PageUp"],["Delete","End","PageDown"],["Up"],["Left","Down","Right"]]

def icon(key,device="target"):
    """Оригинальные векторные пиктограммы: реальные обозначения клавиш и зон мыши."""
    pix=QPixmap(96,72);pix.setDevicePixelRatio(2);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(BORDER),1.1));p.setBrush(QColor("#293638"))
    rect=QRectF(2,2,44,32)
    def glyph(t,rect=rect,color=INK,size=11):
        p.setPen(QColor(color));font=QFont("Segoe UI Symbol");font.setPixelSize(size);font.setBold(True);p.setFont(font)
        p.drawText(rect,Qt.AlignmentFlag.AlignCenter,t)
    def line(a,b,c,d,color=INK,width=1.5):
        p.setPen(QPen(QColor(color),width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawLine(QPointF(a,b),QPointF(c,d))
    if device in ("pad","ps"):
        if key in ("A","B","X","Y"):
            color={"A":"#79e6a4","B":"#ff8585","X":"#8abfff","Y":"#f9dc84"}[key]
            p.setPen(QPen(QColor(color),1.5));p.setBrush(QColor("#263234"));p.drawEllipse(QRectF(10,3,28,28));glyph({"A":"×","B":"○","X":"□","Y":"△"}[key] if device=="ps" else key,rect,color,15)
        elif key.startswith("D-pad") or key.startswith(("Left ","Right ")):
            p.drawRoundedRect(QRectF(8,2,32,32),8,8);glyph({"Up":"↑","Down":"↓","Left":"←","Right":"→"}[key.split()[-1]],rect,INK,19)
        elif key in ("LS","RS"):
            p.drawEllipse(QRectF(9,3,30,30));p.drawEllipse(QRectF(13,7,22,22));glyph({"LS":"L3","RS":"R3"}[key] if device=="ps" else key,rect,INK,10)
        else:
            p.drawRoundedRect(rect,6,6);glyph(({"LT":"L2","RT":"R2","LB":"L1","RB":"R1","Start":"Options","Back":"Share","Guide":"PS","Touchpad":"▭"} if device=="ps" else {"Start":"☰","Back":"▣","Guide":"●","Touchpad":"▭"}).get(key,key),rect,INK,9 if key in ("Start","Back") and device=="ps" else 12)
    elif key in MOUSE:
        # Изображение корпуса, разделённых кнопок и выделенной зоны нажатия.
        body=QRectF(13,2,22,32);p.drawRoundedRect(body,11,11)
        p.setBrush(QColor(ACCENT));p.setPen(Qt.PenStyle.NoPen)
        if key=="Mouse1":p.drawRoundedRect(QRectF(14,3,9,13),4,4)
        elif key=="Mouse2":p.drawRoundedRect(QRectF(25,3,9,13),4,4)
        elif key=="Mouse3" or key.startswith("Wheel"):p.drawRoundedRect(QRectF(22,5,4,9),2,2)
        else:p.drawRoundedRect(QRectF(8,13 if key=="Mouse4" else 21,5,7),2,2)
        line(24,3,24,16,BORDER,1);line(14,17,34,17,BORDER,1)
        if key.startswith("Wheel"):glyph(cap(key),QRectF(32,9,16,18),ACCENT,14)
    elif key in KEY_DEFS:
        p.drawRoundedRect(rect,5,5)
        if key in ("Win","RWin"):
            p.setBrush(QColor(INK));p.setPen(Qt.PenStyle.NoPen)
            for y in (11,18):
                for x in (17,24):p.drawRect(QRectF(x,y,6,6))
            if key=="RWin":glyph("R",QRectF(32,18,12,13),ACCENT,8)
        elif key.startswith("Volume"):
            p.setBrush(QColor(INK));p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(10,14),QPointF(15,14),QPointF(22,8),QPointF(22,28),QPointF(15,22),QPointF(10,22)]))
            if key=="VolumeMute":line(28,13,36,23);line(36,13,28,23)
            else:
                line(28,18,38,18)
                if key=="VolumeUp":line(33,13,33,23)
        elif len(key)==1 and key.isalpha():
            glyph(key,QRectF(4,3,24,23),INK,13)
            glyph(title(key).split(" / ")[-1],QRectF(22,16,23,17),ACCENT,10)
        else:glyph(cap(key).strip(),rect,INK,12 if len(cap(key))<=4 else 9)
    p.end();return QIcon(pix)

def compact_name(key):
    if key in ("Win","RWin"):return "Win" if key=="Win" else "Win R"
    if key in MOUSE:return cap(key) if key.startswith("Mouse") else title(key)
    if group(key) in ("Медиа и система","Дополнительные"):return title(key)
    return cap(key).strip()
def summary(keys):
    return " + ".join(compact_name(k) for k in keys) or "Не назначено"

class Recorder(QDialog):
    """Запись физической клавиатуры, в том числе одиночных модификаторов."""
    def __init__(self,parent):
        super().__init__(parent);self.setWindowTitle("Запись сочетания");self.setMinimumWidth(410);self.keys=[];self.held=set()
        l=QVBoxLayout(self);l.setContentsMargins(22,22,22,22)
        l.addWidget(QLabel("Нажмите нужные клавиши"));self.info=QLabel("Отпустите все клавиши для завершения записи.");self.info.setWordWrap(True);l.addWidget(self.info)
        b=QPushButton("Отмена");b.clicked.connect(self.reject);l.addWidget(b)
    def eventFilter(self,obj,event):
        if not self.isActiveWindow():return False
        if event.type() in (QEvent.Type.KeyPress,QEvent.Type.KeyRelease):
            if event.isAutoRepeat():return True
            vk=event.nativeVirtualKey();scan=event.nativeScanCode();ext=bool(scan&0x100 or scan&0xe000)
            k=native_key(vk,scan,ext)
            if not k:
                # Qt synthetic events (и тесты) не всегда имеют нативный VK.
                q=event.key()
                k=next((n for n in TARGETS if len(n)==1 and n.isascii() and ord(n)==q),None)
            if not k:return True
            if event.type()==QEvent.Type.KeyPress:
                if k not in self.keys:self.keys.append(k)
                self.held.add(k);self.info.setText(summary(self.keys))
            else:
                self.held.discard(k)
                if self.keys and not self.held:self.accept()
            return True
        return False
    def record(self):
        app=QApplication.instance();app.installEventFilter(self)
        try:return self.keys if self.exec() else None
        finally:app.removeEventFilter(self)

class KeyPicker(QDialog):
    def __init__(self,parent,initial=()):
        super().__init__(parent);self.setWindowTitle("Назначение · клавиши и мышь");self.keys=list(dict.fromkeys(initial));self.category=GROUPS[0]
        screen=QApplication.primaryScreen().availableGeometry();self.resize(min(950,screen.width()-28),min(660,screen.height()-38))
        l=QVBoxLayout(self);l.setContentsMargins(20,18,20,18);l.setSpacing(10)
        heading=QLabel("Создайте назначение");heading.setObjectName("title");l.addWidget(heading)
        help=QLabel("Нажимайте клавиши, чтобы добавить их в сочетание. Повторный выбор удаляет клавишу. Все выбранные действия выполняются одновременно.");help.setWordWrap(True);help.setObjectName("muted");l.addWidget(help)
        selected=QFrame();selected.setObjectName("soft");sl=QVBoxLayout(selected);sl.setContentsMargins(12,9,12,9);sl.setSpacing(5)
        self.chosen=QLabel();self.chosen.setWordWrap(True);self.chosen.setObjectName("accent");sl.addWidget(self.chosen)
        self.selected_scroll=QScrollArea();self.selected_scroll.setObjectName("selectionscroll");self.selected_scroll.setWidgetResizable(True);self.selected_scroll.setFixedHeight(60)
        self.selected_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.selected_box=QWidget();self.selected_box.setObjectName("selectionstrip");self.selected_layout=QHBoxLayout(self.selected_box);self.selected_layout.setContentsMargins(0,0,0,0);self.selected_scroll.setWidget(self.selected_box);sl.addWidget(self.selected_scroll);l.addWidget(selected)
        top=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText("Поиск: Win, громкость, F24, мышь…");self.search.textChanged.connect(self.rebuild);top.addWidget(self.search,1)
        rec=QPushButton("Записать с клавиатуры");rec.clicked.connect(self.record);top.addWidget(rec)
        clear=QPushButton("Очистить");clear.clicked.connect(self.clear);top.addWidget(clear);l.addLayout(top)
        tabs=QHBoxLayout();tabs.setSpacing(4);self.tabs={}
        for name in GROUPS:
            b=QPushButton(name);b.setObjectName("chip");b.setCheckable(True);b.clicked.connect(lambda _,g=name:self.change(g));self.tabs[name]=b;tabs.addWidget(b)
        l.addLayout(tabs)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);l.addWidget(self.scroll,1)
        self.footer=QLabel("Выберите клавишу или мышь. Виртуальный вывод на геймпад пока не реализован.");self.footer.setWordWrap(True);self.footer.setObjectName("muted");l.addWidget(self.footer)
        actions=QHBoxLayout();actions.addStretch();cancel=QPushButton("Отмена");cancel.clicked.connect(self.reject);actions.addWidget(cancel)
        ok=QPushButton("Применить назначение");ok.setObjectName("primary");ok.clicked.connect(self.accept);actions.addWidget(ok);l.addLayout(actions)
        self.buttons={};self.rebuild();self.refresh()
    def change(self,g):
        self.category=g
        if self.search.text():self.search.clear()
        else:self.rebuild()
    def rebuild(self,*_):
        query=self.search.text().strip().casefold()
        for g,b in self.tabs.items():b.setChecked(g==self.category and not query)
        old=self.scroll.takeWidget()
        if old:old.hide();old.deleteLater()
        content=QWidget();layout=QVBoxLayout(content);layout.setContentsMargins(0,4,0,4);layout.setSpacing(5);self.buttons={}
        if query:
            keys=[k for k in TARGETS if query in " ".join((k,cap(k),title(k),group(k))).casefold()]
            rows=[keys[i:i+5] for i in range(0,len(keys),5)];full=True
        elif self.category=="Клавиатура":rows=KEY_ROWS;full=False
        elif self.category=="Цифровой блок":rows=NUM_ROWS;full=False
        elif self.category=="Навигация":rows=NAV_ROWS;full=False
        else:
            keys=[k for k in TARGETS if group(k)==self.category];rows=[keys[i:i+5] for i in range(0,len(keys),5)];full=True
        if not rows:layout.addWidget(QLabel("Ничего не найдено. Попробуйте другое название."))
        for keys in rows:
            line=QHBoxLayout();line.setSpacing(4)
            for k in keys:
                b=QToolButton();b.setObjectName("keycap");b.setCheckable(True);b.setChecked(k in self.keys);b.setIcon(icon(k));b.setIconSize(QSize(40,30));b.setToolTip(title(k));b.setAccessibleName(title(k))
                if full:
                    b.setText(title(k) if len(title(k))<=24 else title(k)[:22]+"…");b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon);b.setMinimumHeight(54);b.setMinimumWidth(105)
                else:
                    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly);b.setFixedHeight(37);b.setMinimumWidth(43);b.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
                b.clicked.connect(lambda _,k=k:self.toggle(k));line.addWidget(b,(5 if k=="Space" else 2 if k in ("Shift","RShift","Backspace","Tab","CapsLock","Enter") else 1) if not full else 1);self.buttons[k]=b
            if not full and self.category!="Клавиатура":line.addStretch(5)
            layout.addLayout(line)
        layout.addStretch();self.scroll.setWidget(content)
    def toggle(self,k):
        if k in self.keys:self.keys.remove(k)
        else:self.keys.append(k)
        self.refresh()
    def clear(self):self.keys.clear();self.refresh()
    def record(self):
        rec=Recorder(self);keys=rec.record();rec.deleteLater()
        if keys is not None:self.keys=list(dict.fromkeys(keys));self.refresh()
    def refresh(self):
        self.chosen.setText("Сочетание: "+summary(self.keys))
        while self.selected_layout.count():
            item=self.selected_layout.takeAt(0)
            widget=item.widget()
            if widget:widget.hide();widget.deleteLater()
        for k in self.keys:
            b=QPushButton(compact_name(k)+"  ×");b.setIcon(icon(k));b.setIconSize(QSize(32,24));b.setToolTip("Удалить "+title(k));b.clicked.connect(lambda _,k=k:self.toggle(k));self.selected_layout.addWidget(b)
        if not self.keys:self.selected_layout.addWidget(QLabel("Пока ничего не выбрано"))
        self.selected_layout.addStretch()
        for k,b in self.buttons.items():b.setChecked(k in self.keys)
