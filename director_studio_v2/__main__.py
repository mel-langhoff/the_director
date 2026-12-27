from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QFileDialog,QMessageBox,QTextBrowser,QLineEdit,QSpinBox,QSizePolicy,QComboBox,QDoubleSpinBox,QInputDialog,QScrollArea)
from PySide6.QtCore import QThread,Qt,QRect,QPoint,Signal
from PySide6.QtGui import QPixmap,QImageReader,QPainter,QPen,QColor
from .core import Session, HOME, summary, health
from .imaging import load, stats
import shutil
from pathlib import Path

class Worker(QThread):
    progress=Signal(str)
    def run(self):
        try:self.result=self.task()
        except Exception as e:self.error=str(e) or type(e).__name__

class Picture(QLabel):
    selected=Signal(object)
    def __init__(self,selectable=False):
        super().__init__('—')
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.setMinimumSize(120,150)
        self.setStyleSheet('background:#fff6fa;color:#675364;border-radius:8px')
        self.pic=None
        self.selectable=selectable
        self.box=None
        self.anchor=None
        self.file=None

    def load(self,path):
        if path!=self.file:
            self.box=None
            self.file=path
        if not path:
            self.pic=None
            self.setText('Awaiting preview')
            return
        reader=QImageReader(str(path))
        reader.setAutoTransform(True)
        self.pic=QPixmap.fromImage(reader.read())
        if self.pic.isNull():self.setText('Cannot display image')
        else:self.fit()

    def area(self):
        if not self.pic or self.pic.isNull():return QRect()
        sz=self.pic.size().scaled(self.contentsRect().size(),Qt.KeepAspectRatio)
        return QRect((self.width()-sz.width())//2,(self.height()-sz.height())//2,sz.width(),sz.height())

    def point(self,pos):
        a=self.area()
        return (max(0,min(self.pic.width(),round((pos.x()-a.x())/a.width()*self.pic.width()))),
                max(0,min(self.pic.height(),round((pos.y()-a.y())/a.height()*self.pic.height()))))

    def mousePressEvent(self,event):
        if self.selectable and self.area().contains(event.position().toPoint()) and event.button()==Qt.LeftButton:
            self.anchor=self.point(event.position())
            self.box=None
            self.update()

    def mouseMoveEvent(self,event):
        if self.anchor is not None:
            x,y=self.anchor;r,b=self.point(event.position())
            self.box=(min(x,r),min(y,b),max(x,r),max(y,b))
            self.update()

    def mouseReleaseEvent(self,event):
        if self.anchor is not None:
            self.mouseMoveEvent(event)
            self.anchor=None
            self.selected.emit(self.box)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.box and self.pic and not self.pic.isNull():
            a=self.area();x,y,r,b=self.box
            rect=QRect(round(a.x()+x*a.width()/self.pic.width()),round(a.y()+y*a.height()/self.pic.height()),
                       round((r-x)*a.width()/self.pic.width()),round((b-y)*a.height()/self.pic.height()))
            painter=QPainter(self)
            painter.setPen(QPen(QColor('#ed1783'),2,Qt.DashLine))
            painter.drawRect(rect)
            painter.end()

    def fit(self):
        if self.pic and not self.pic.isNull():self.setPixmap(self.pic.scaled(self.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()

class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.s=self.worker=None
        self.setWindowTitle('The Director 2.0   /   Understudy')
        self.resize(1320,880)
        self.setStyleSheet("""
        QWidget{background:#201623;color:#fff2fa;font:14px 'Segoe UI'}
        QPushButton,QLineEdit,QTextBrowser,QSpinBox{background:#37253d;border:1px solid #604263;border-radius:6px;padding:8px}
        QPushButton:hover{border-color:#ff91c8} QPushButton:disabled{color:#977e92}
        QPushButton#go{background:#ffabd6;color:#32152c;font-weight:bold}
        """)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        def row():
            r=QHBoxLayout()
            layout.addLayout(r)
            return r
        self.buttons={}
        def btn(r,title,fn,accent=False):
            b=QPushButton(title)
            if accent:b.setObjectName('go')
            b.clicked.connect(lambda:self.safe(fn))
            r.addWidget(b)
            self.buttons[title]=b
        r=row()
        label=QLabel('The Director 2.0')
        label.setStyleSheet('font:bold 28px Georgia;color:#ffabd6')
        r.addWidget(label)
        r.addStretch()
        btn(r,'New pair',self.create,True)
        btn(r,'Open session',self.open_session)
        btn(r,'Undo',lambda:self.s.move(-1))
        btn(r,'Redo',lambda:self.s.move(1))
        btn(r,'Export current',self.export)
        btn(r,'Check services',lambda:self.start(health))
        btn(r,'Session files',self.open_folder)
        self.pics=[]
        r=QHBoxLayout()
        layout.addLayout(r,4)
        for name in ['Original photo','Current stencil','Proposed revision']:
            v=QVBoxLayout()
            r.addLayout(v,1)
            v.addWidget(QLabel(name))
            pic=Picture(name=='Current stencil')
            if name=='Current stencil':pic.selected.connect(self.region_selected)
            self.pics.append(pic)
            v.addWidget(pic,1)
        self.history=QTextBrowser()
        layout.addWidget(self.history,2)
        self.note=QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        layout.addWidget(self.note)
        r=row()
        self.text=QLineEdit()
        self.text.setMaxLength(1000)
        self.text.setPlaceholderText('Type a correction, e.g. Fix the eyes, or ask a question')
        self.text.returnPressed.connect(lambda:self.buttons['Send'].click())
        r.addWidget(self.text,1)
        btn(r,'Send',self.ask,True)
        btn(r,'Force edit',self.propose)
        btn(r,'Use suggestion',self.use_suggestion)
        btn(r,'Compare',self.compare)
        btn(r,'Open overlay',self.overlay)
        r=row()
        self.mode=QComboBox()
        for label,value in [('Whole stencil','whole'),('Selected rectangle','region'),('Human face','face')]:self.mode.addItem(label,value)
        r.addWidget(self.mode)
        r.addWidget(QLabel('Face #'))
        self.face=QSpinBox()
        self.face.setRange(1,10)
        r.addWidget(self.face)
        self.adapter=QLineEdit()
        self.adapter.setPlaceholderText('Adapter ID (blank for base)')
        r.addWidget(self.adapter,1)
        self.strength=QDoubleSpinBox()
        self.strength.setRange(.1,1.5);self.strength.setValue(1.0);self.strength.setSingleStep(.1)
        r.addWidget(QLabel('LoRA'));r.addWidget(self.strength)
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42)
        r.addWidget(QLabel('Seed'));r.addWidget(self.seed)
        r=row()
        btn(r,'Edit proposal',self.edit_proposal)
        btn(r,'Approve generation',self.generate,True)
        btn(r,'Resume known job',self.resume)
        btn(r,'Reassess',lambda:self.start(self.s.evaluate))
        btn(r,'Keep preview',lambda:self.s.decide(True))
        btn(r,'Discard',self.discard)
        self.status=QLabel('Choose New pair to begin.')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.refresh()
    def safe(self,fn):
        try:
            self.status.clear()
            fn()
            if not self.worker:self.refresh()
        except Exception as e:QMessageBox.warning(self,'The Director',str(e))
    def refresh(self):
        s=self.s
        enabled={'New pair','Open session','Check services'}
        if s:
            st=s.state
            p=st['pending']
            enabled.update(['Export current','Send','Compare','Open overlay','Session files'])
            if not p:
                enabled.update({'Force edit','Use suggestion'})
                if st['cursor']:enabled.add('Undo')
                if st['cursor']+1<len(st['versions']):enabled.add('Redo')
            else:
                enabled.add('Discard')
                if p['status']=='proposed':enabled.update({'Approve generation','Edit proposal'})
                if p['status']=='started':enabled.add('Resume known job')
                if p['status']=='preview':
                    enabled.add('Reassess')
                    if p.get('assessment'):enabled.add('Keep preview')
            for pic,path in zip(self.pics,[s.photo,s.current,s.path(p['candidate']) if p and 'candidate' in p else None]):pic.load(path)
            self.history.setPlainText('\n\n'.join(('You' if m['role']=='user' else 'Director')+'   '+m['content'] for m in st['chat']))
            self.history.verticalScrollBar().setValue(self.history.verticalScrollBar().maximum())
            if p:
                scope={'whole':'Whole stencil may change','region':f"Rectangle {p.get('box')} (outside pixels protected)",'face':f"Human face {p.get('face')} → {p.get('base_face')} (whole oval)" }[p['mode']]
                self.note.setText(f"{scope} • {p['adapter'] or 'unadapted Backstage workflow'} • seed {p['seed']} • {p['status']}\n{p['objective']}\n"+p.get('assessment','Check ComfyUI history before retrying.' if p['status']=='started' else 'Approve generation to queue one job.'))
            else:
                self.note.setText(f"Revision {st['cursor']} • Drag a rectangle on the current stencil for a localized attempt. Use Human face only for a detected human face.")
            if p and p['mode']=='region':self.pics[1].box=tuple(p['box']);self.pics[1].update()
            for field in (self.mode,self.face,self.adapter,self.strength,self.seed):field.setEnabled(not p)
        for name,b in self.buttons.items():b.setEnabled(name in enabled)
    def create(self):
        files=[]
        for label in ['Choose the original photo','Choose the matching stencil']:
            path=QFileDialog.getOpenFileName(self,label,'','Images (*.png *.jpg *.jpeg *.bmp *.webp)')[0]
            if not path:return
            files.append(path)
        self.s=Session.create(*files)
        self.text.clear()
    def open_session(self):
        name=QFileDialog.getOpenFileName(self,'Open saved session',str(HOME),'Session (session.json)')[0]
        if name:
            self.s=Session.open_saved(Path(name).parent)
            self.text.clear()
    def open_folder(self):
        import os
        os.startfile(str(self.s.folder))
    def export(self):
        src=self.s.current
        name=QFileDialog.getSaveFileName(self,'Export a new copy','stencil'+src.suffix,'Image (*'+src.suffix+')')[0]
        if name:
            with open(name,'xb') as dest,src.open('rb') as f:shutil.copyfileobj(f,dest)
            self.status.setText('Saved '+name)
    def start(self,task):
        self.setEnabled(False)
        self.status.setText('Working locally…')
        w=self.worker=Worker()
        w.task=task
        w.error=''
        w.result=None
        w.progress.connect(self.status.setText)
        w.finished.connect(self.finished)
        w.start()
    def finished(self):
        w=self.worker
        self.worker=None
        self.setEnabled(True)
        self.refresh()
        self.status.setText(w.error or str(w.result or 'Ready'))
        if w.error:QMessageBox.warning(self,'Operation failed',w.error)
        w.deleteLater()
    def region_selected(self,box):
        if self.s and not self.s.state['pending']:
            self.mode.setCurrentIndex(self.mode.findData('region'))
            self.status.setText(f'Selected rectangle {box}. Original and stencil must have matching framing.')
    def send_args(self):
        return (self.text.text(),self.mode.currentData(),self.face.value(),self.adapter.text().strip(),self.strength.value(),self.pics[1].box,self.seed.value())
    def ask(self):
        args=self.send_args()
        self.start(lambda:self.s.send(*args))
    def compare(self):
        def work():
            self.s.log('assistant',summary(self.s.compare(self.s.current)))
            return 'Human facial geometry comparison saved. For animals, use the tonal comparison after generation and visual review.'
        self.start(work)
    def overlay(self):
        import os
        p=self.s.current
        overlay=p.parent/(p.name+'-qa')/'comparison.png'
        if not overlay.exists():raise ValueError('Click Compare first.')
        os.startfile(str(overlay))
    def propose(self):
        args=self.send_args()
        self.start(lambda:self.s.send(*args,force=True))
    def use_suggestion(self):
        suggestion=self.s.suggestion()
        txt,ok=QInputDialog.getMultiLineText(self,'Use latest advice','Edit the advice into a correction instruction (up to 1000 characters)',suggestion)
        if ok:
            self.text.setText(txt[:1000])
            if len(txt)>1000:raise ValueError('Shorten the advice before sending. Nothing was queued.')
            self.propose()
    def edit_proposal(self):
        p=self.s.state['pending']
        txt,ok=QInputDialog.getMultiLineText(self,'Edit direction','Correction instruction',p['objective'])
        if ok:self.s.edit_proposal(txt)
    def generate(self):
        if QMessageBox.question(self,'Approve one local FLUX job?',self.note.text()+'\nQueue one correction? The original will remain unchanged.')==QMessageBox.Yes:
            self.start(lambda:self.s.generate(approved=True,progress=self.worker.progress.emit))
    def discard(self):
        if self.s.state['pending']['status']=='started':
            if QMessageBox.question(self,'Discard proposal','A ComfyUI job could still be running. Check ComfyUI history. Discarding does not cancel it. Discard anyway?')!=QMessageBox.Yes:return
        self.s.decide(False)
    def resume(self):
        if QMessageBox.question(self,'Resume known job','Collect the confirmed existing prompt or saved candidate. No new request will be submitted if the prompt is unknown. Continue?')==QMessageBox.Yes:
            self.start(lambda:self.s.generate(approved=True,resume=True,progress=self.worker.progress.emit))
    def closeEvent(self,event):
        if self.worker:
            event.ignore()
            self.status.setText('Please wait for the operation to finish. Generation may still be running.')
        else:event.accept()

if __name__=='__main__':
    app=QApplication([])
    window=Studio()
    window.show()
    app.exec()
