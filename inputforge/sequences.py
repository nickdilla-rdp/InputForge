"""Редактор ограниченных одноразовых последовательностей."""
import copy
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,QPushButton,QSpinBox
from .core import Binding

class SequenceDialog(QDialog):
    def __init__(self,host,steps,pick_target):
        super().__init__(host);self.host=host;self.steps=copy.deepcopy(steps);self.pick_target=pick_target
        self.setWindowTitle("Последовательность действий");self.resize(620,475)
        l=QVBoxLayout(self);l.setContentsMargins(20,20,20,20);l.setSpacing(10)
        info=QLabel("Добавьте шаги по порядку: удержание клавиш и пауза после отпускания. Запуск — один раз за нажатие.");info.setWordWrap(True);l.addWidget(info)
        self.list=QListWidget();l.addWidget(self.list,1);self.list.currentRowChanged.connect(self.load_step)
        timings=QHBoxLayout();timings.addWidget(QLabel("Удержание"));self.hold=QSpinBox();self.hold.setRange(10,10000);self.hold.setSuffix(" мс");self.hold.setValue(100);timings.addWidget(self.hold)
        timings.addWidget(QLabel("Пауза"));self.pause=QSpinBox();self.pause.setRange(0,10000);self.pause.setSuffix(" мс");self.pause.setValue(100);timings.addWidget(self.pause);l.addLayout(timings)
        self.hold.valueChanged.connect(self.update_step);self.pause.valueChanged.connect(self.update_step)
        r=QHBoxLayout()
        for title,fn in (("＋ Добавить",self.add),("Изменить",self.change),("↑",lambda:self.move(-1)),("↓",lambda:self.move(1)),("Удалить",self.remove)):
            b=QPushButton(title);b.clicked.connect(fn);r.addWidget(b)
        l.addLayout(r);self.status=QLabel("");self.status.setWordWrap(True);l.addWidget(self.status)
        r=QHBoxLayout();r.addStretch();cancel=QPushButton("Отмена");cancel.clicked.connect(self.reject);r.addWidget(cancel);self.ok=QPushButton("Назначить");self.ok.setObjectName("primary");self.ok.clicked.connect(self.accept);r.addWidget(self.ok);l.addLayout(r)
        self.refresh(0)
    def refresh(self,index):
        self.list.blockSignals(True);self.list.clear()
        for i,s in enumerate(self.steps):
            self.list.addItem(f"{i+1:02}.  {self.host.action_name(Binding(s['target']))}  ·  {s['hold_ms']} мс  +  пауза {s['pause_ms']} мс")
        self.list.setCurrentRow(min(max(0,index),len(self.steps)-1));self.list.blockSignals(False);self.load_step(self.list.currentRow())
        try:Binding(sequence=self.steps).validate();self.status.setText(f"Шагов: {len(self.steps)} · {sum(s['hold_ms']+s['pause_ms'] for s in self.steps)/1000:.2f} сек.");self.ok.setEnabled(bool(self.steps))
        except ValueError as exc:self.status.setText(str(exc));self.ok.setEnabled(False)
    def load_step(self,i):
        if not 0<=i<len(self.steps):return
        self.hold.blockSignals(True);self.pause.blockSignals(True)
        self.hold.setValue(self.steps[i]["hold_ms"]);self.pause.setValue(self.steps[i]["pause_ms"])
        self.hold.blockSignals(False);self.pause.blockSignals(False)
    def update_step(self,*_):
        i=self.list.currentRow()
        if 0<=i<len(self.steps):
            self.steps[i]["hold_ms"]=self.hold.value();self.steps[i]["pause_ms"]=self.pause.value();self.refresh(i)
    def add(self):
        if len(self.steps)>=32:return
        target=self.pick_target("")
        if target:self.steps.append({"target":target,"hold_ms":self.hold.value(),"pause_ms":self.pause.value()});self.refresh(len(self.steps)-1)
    def change(self):
        i=self.list.currentRow()
        if 0<=i<len(self.steps):
            target=self.pick_target(self.steps[i]["target"])
            if target:self.steps[i]["target"]=target;self.refresh(i)
    def move(self,delta):
        i=self.list.currentRow();j=i+delta
        if 0<=i<len(self.steps) and 0<=j<len(self.steps):self.steps[i],self.steps[j]=self.steps[j],self.steps[i];self.refresh(j)
    def remove(self):
        i=self.list.currentRow()
        if 0<=i<len(self.steps):self.steps.pop(i);self.refresh(i)
