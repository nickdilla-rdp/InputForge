"""Сглаженная иллюстрация симметричного контроллера с раскладкой PlayStation."""
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QColor,QFont,QPainterPath,QPen,QLinearGradient,QRadialGradient

PS_POS={
 "LT":(.22,.075),"LB":(.22,.16),"RT":(.78,.075),"RB":(.78,.16),
 "D-pad Up":(.23,.34),"D-pad Left":(.18,.41),"D-pad Right":(.28,.41),"D-pad Down":(.23,.48),
 "Y":(.77,.34),"X":(.72,.41),"B":(.82,.41),"A":(.77,.48),
 "LS":(.365,.60),"RS":(.635,.60),"Back":(.36,.27),"Start":(.64,.27),"Guide":(.5,.70),"Touchpad":(.5,.33),
}
def draw_ps(p,left,top,iw,ih):
    p.save();p.translate(left,top);p.scale(iw/440,ih/285)
    def rect(x,y,w,h,r=5,fill="#202c30",stroke="#657677"):
        p.setPen(QPen(QColor(stroke),1.25));p.setBrush(QColor(fill));p.drawRoundedRect(QRectF(x,y,w,h),r,r)
    def circle(x,y,r,fill="#1b2528",stroke="#6a7f7d"):
        p.setPen(QPen(QColor(stroke),1.1));p.setBrush(QColor(fill));p.drawEllipse(QPointF(x,y),r,r)
    def text(x,y,w,h,v,size=12,color="#dbe8e6"):
        p.setPen(QColor(color));f=QFont("Segoe UI Symbol");f.setPixelSize(size);f.setBold(True);p.setFont(f);p.drawText(QRectF(x,y,w,h),Qt.AlignmentFlag.AlignCenter,v)
    # Верхние триггеры и плечи.
    for x,label in ((64,"L2"),(310,"R2")):
        rect(x,10,66,36,9,"#1c272b");text(x,9,66,22,label,10)
    # Корпус: сглаженная симметричная форма, собственная иллюстрация.
    path=QPainterPath();path.moveTo(85,35);path.cubicTo(48,43,29,87,23,128);path.cubicTo(9,199,-5,256,35,270)
    path.cubicTo(73,287,105,222,127,198);path.cubicTo(150,180,170,207,220,208)
    path.cubicTo(270,207,290,180,313,198);path.cubicTo(335,222,367,287,405,270)
    path.cubicTo(445,256,431,199,417,128);path.cubicTo(411,87,392,43,355,35);path.cubicTo(312,18,128,18,85,35);path.closeSubpath()
    gradient=QLinearGradient(0,32,0,280);gradient.setColorAt(0,QColor("#495a5b"));gradient.setColorAt(.35,QColor("#293b3e"));gradient.setColorAt(1,QColor("#172225"))
    p.setBrush(gradient);p.setPen(QPen(QColor("#6f8584"),1.7));p.drawPath(path)
    for x,label in ((65,"L1"),(309,"R1")):
        rect(x,34,65,22,7,"#263538");text(x,34,65,22,label,11)
    # Сенсорная панель и центральные кнопки.
    rect(167,52,106,83,12,"#1c292b","#7b918f")
    p.setBrush(QColor("#7de3cf"));p.setPen(Qt.PenStyle.NoPen);p.drawRoundedRect(QRectF(197,49,46,3),2,2)
    for x,label in ((145,"Share"),(275,"Opt")):
        rect(x,68,21,17,4,"#1d292a");text(x-6,54,33,13,label,8)
    for x,y,v in ((101,97,"↑"),(79,117,"←"),(123,117,"→"),(101,137,"↓")):
        rect(x-11,y-12,22,24,5,"#172427");text(x-11,y-12,22,24,v,13)
    for k,g,color in (("Y","△","#85e2b0"),("X","□","#ffafdc"),("B","○","#ffa4a3"),("A","×","#a8caff")):
        x,y=PS_POS[k];x*=440;y*=285;circle(x,y,15);text(x-15,y-15,30,30,g,20,color)
    for x in (161,279):
        circle(x,171,31,"#1e2a2c","#5c7372")
        glow=QRadialGradient(x-7,164,29);glow.setColorAt(0,QColor("#415052"));glow.setColorAt(1,QColor("#162325"))
        p.setBrush(glow);p.setPen(QPen(QColor("#7a8d8d"),1.4));p.drawEllipse(QPointF(x,171),23,23)
        circle(x,171,15,"#253436","#46595b")
    circle(220,200,12,"#192729","#809793");text(208,188,24,24,"PS",9)
    p.restore()
