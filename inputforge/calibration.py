"""Настройка нестандартных контроллеров по фактическим показаниям SDL/WinMM."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QCheckBox,QPushButton,QScrollArea,QDoubleSpinBox
from .controllers import RawLayout
from .core import BUTTONS

class Calibration(QDialog):
    def __init__(self,host,device,combo_factory):
        super().__init__(host);self.host=host;self.device=device;self.setWindowTitle("Соответствие кнопок и осей");self.resize(760,640)
        self.current=host.input.layouts.get(device)
        l=QVBoxLayout(self);l.setContentsMargins(20,16,20,16);l.setSpacing(10)
        head=QLabel(device.name);head.setObjectName("heading");head.setWordWrap(True);l.addWidget(head)
        note=QLabel("Нажимайте физические кнопки и двигайте стиками. Выберите их номера по показаниям ниже. Нумерация в InputForge начинается с 1.");note.setWordWrap(True);l.addWidget(note)
        self.raw=QLabel("Ожидание данных…");self.raw.setObjectName("accent");self.raw.setWordWrap(True);l.addWidget(self.raw)
        area=QScrollArea();area.setWidgetResizable(True);body=QWidget();grid=QGridLayout(body);grid.setSpacing(7)
        self.axes=[];self.inverts=[];self.buttons={}
        for i,text in enumerate(("Левый стик X","Левый стик Y","Правый стик X","Правый стик Y")):
            grid.addWidget(QLabel(text),i,0);field=combo_factory();field.addItem("Не используется",-1)
            for j in range(min(device.axes,64)):field.addItem(f"Ось {j+1}",j)
            field.setCurrentIndex(max(0,field.findData(self.current.axes[i])));grid.addWidget(field,i,1)
            invert=QCheckBox("Инверсия");invert.setChecked(self.current.invert[i]);grid.addWidget(invert,i,2);self.axes.append(field);self.inverts.append(invert)
        grid.addWidget(QLabel("Крестовина / POV"),4,0);self.hat=combo_factory();self.hat.addItem("Не используется",-1)
        for i in range(min(device.hats,16)):self.hat.addItem(f"POV {i+1}",i)
        self.hat.setCurrentIndex(max(0,self.hat.findData(self.current.hat)));grid.addWidget(self.hat,4,1)
        self.triggers=[]
        for i,key in enumerate(("LT","RT")):
            r=5+i;grid.addWidget(QLabel(host.pad_name(key)+" · аналоговая ось"),r,0)
            field=combo_factory();field.addItem("Цифровая кнопка",-1)
            for j in range(min(device.axes,64)):field.addItem(f"Ось {j+1}",j)
            field.setCurrentIndex(max(0,field.findData(self.current.trigger_axes[i])));grid.addWidget(field,r,1)
            rest=QDoubleSpinBox();full=QDoubleSpinBox()
            for spin,v,title in ((rest,self.current.trigger_rest[i],"Нейтраль"),(full,self.current.trigger_full[i],"Полное нажатие")):
                spin.setRange(-1,1);spin.setDecimals(3);spin.setSingleStep(.05);spin.setValue(v);spin.setToolTip(title)
            grid.addWidget(rest,r,2);grid.addWidget(full,r,3)
            a=QPushButton("Отпущен");b=QPushButton("Нажат")
            a.clicked.connect(lambda checked=False,field=field,spin=rest:self.capture_axis(field,spin))
            b.clicked.connect(lambda checked=False,field=field,spin=full:self.capture_axis(field,spin))
            grid.addWidget(a,r,4);grid.addWidget(b,r,5);self.triggers.append((field,rest,full))
        keys=[k for k in BUTTONS if not k.startswith(("Left ","Right "))]
        for i,key in enumerate(keys):
            r=8+i//2;col=(i%2)*3
            grid.addWidget(QLabel(host.pad_name(key)),r,col)
            field=combo_factory();field.addItem("Не назначено",-1)
            for j in range(min(device.buttons,128)):field.addItem(f"Кнопка {j+1}",j)
            field.setCurrentIndex(max(0,field.findData(self.current.buttons.get(key,-1))));grid.addWidget(field,r,col+1,1,2);self.buttons[key]=field
        area.setWidget(body);l.addWidget(area,1)
        foot=QLabel("Для аналогового триггера выберите ось, отпустите его и нажмите «Отпущен», затем полностью нажмите и нажмите «Нажат». Цифровой режим использует номер кнопки ниже.");foot.setWordWrap(True);foot.setObjectName("muted");l.addWidget(foot)
        actions=QHBoxLayout();reset=QPushButton("Восстановить предложенную схему");reset.clicked.connect(self.reset);actions.addWidget(reset);actions.addStretch()
        cancel=QPushButton("Отмена");cancel.clicked.connect(self.reject);actions.addWidget(cancel)
        save=QPushButton("Сохранить соответствие");save.setObjectName("primary");save.clicked.connect(self.validate_accept);actions.addWidget(save);l.addLayout(actions)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(60);self.poll()
    def capture_axis(self,field,spin):
        raw=self.host.input.raw(self.device.id);i=field.currentData()
        if raw and 0<=i<len(raw.axes):spin.setValue(raw.axes[i])
    def validate_accept(self):
        try:self.layout_value();self.accept()
        except ValueError as exc:self.raw.setText(str(exc))
    def reset(self):
        d=RawLayout.default(self.device)
        for f,v,inv,i in zip(self.axes,d.axes,self.inverts,d.invert):f.setCurrentIndex(max(0,f.findData(v)));inv.setChecked(i)
        self.hat.setCurrentIndex(max(0,self.hat.findData(d.hat)))
        for i,(field,rest,full) in enumerate(self.triggers):field.setCurrentIndex(max(0,field.findData(d.trigger_axes[i])));rest.setValue(d.trigger_rest[i]);full.setValue(d.trigger_full[i])
        for k,f in self.buttons.items():f.setCurrentIndex(max(0,f.findData(d.buttons.get(k,-1))))
    def layout_value(self):
        return RawLayout(tuple(f.currentData() for f in self.axes),tuple(f.isChecked() for f in self.inverts),
                         {k:f.currentData() for k,f in self.buttons.items() if f.currentData()>=0},self.hat.currentData(),tuple(f.currentData() for f,_,_ in self.triggers),tuple(r.value() for _,r,_ in self.triggers),tuple(v.value() for _,_,v in self.triggers)).validate()
    def poll(self):
        sample=self.host.input.raw(self.device.id)
        if sample is None:self.raw.setText("Устройство отключено. Подключите его снова.");return
        axes="  ".join(f"{i+1}: {v:+.2f}" for i,v in enumerate(sample.axes))
        buttons=", ".join(str(i+1) for i in sorted(sample.buttons)) or "—"
        self.raw.setText(f"Физические кнопки: {buttons}\nОси: {axes}\nPOV: {', '.join(str(h) for h in sample.hats) or '—'}")
    def done(self,result):
        self.timer.stop();super().done(result)
