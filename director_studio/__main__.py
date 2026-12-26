from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QFileDialog,QMessageBox,QTextBrowser,QLineEdit,QSpinBox,QSizePolicy)
from PySide6.QtCore import QThread,Qt
from PySide6.QtGui import QPixmap,QImageReader
from .core import Session, HOME, summary
import shutil
from pathlib import Path

class Worker(QThread):
    def run(self):
        try:self.result=self.task()
        except Exception as e:self.error=str(e) or type(e).__name__

class Picture(QLabel):
    def __init__(self):
        super().__init__('—')
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.setMinimumSize(120,150)
        self.setStyleSheet('background:#fff6fa;color:#675364;border-radius:8px')
        self.pic=None
    def load(self,path):
        if not path:
            self.pic=None
            self.setText('Awaiting preview')
            return
        reader=QImageReader(str(path))
        reader.setAutoTransform(True)
        self.pic=QPixmap.fromImage(reader.read())
        if self.pic.isNull():self.setText('Cannot display image')
        else:self.fit()
    def fit(self):
        if self.pic and not self.pic.isNull():self.setPixmap(self.pic.scaled(self.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()

class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.s=self.worker=None
        self.setWindowTitle('The Director   /   Understudy')
        self.resize(1150,800)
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
        label=QLabel('The Director')
        label.setStyleSheet('font:bold 28px Georgia;color:#ffabd6')
        r.addWidget(label)
        r.addStretch()
        btn(r,'New pair',self.create,True)
        btn(r,'Open session',self.open_session)
        btn(r,'Undo',lambda:self.s.move(-1))
        btn(r,'Redo',lambda:self.s.move(1))
        btn(r,'Export current',self.export)
        self.pics=[]
        r=QHBoxLayout()
        layout.addLayout(r,4)
        for name in ['Original photo','Current stencil','Proposed revision']:
            v=QVBoxLayout()
            r.addLayout(v,1)
            v.addWidget(QLabel(name))
            pic=Picture()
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
        self.text.setMaxLength(600)
        self.text.setPlaceholderText('Ask about the comparison or describe one face correction')
        self.text.returnPressed.connect(lambda:self.buttons['Ask'].click())
        r.addWidget(self.text,1)
        btn(r,'Ask',self.ask)
        btn(r,'Compare',self.compare)
        btn(r,'Open overlay',self.overlay)
        r=row()
        r.addWidget(QLabel('Photo face'))
        self.face=QSpinBox()
        self.face.setRange(1,10)
        r.addWidget(self.face)
        self.adapter=QLineEdit()
        self.adapter.setPlaceholderText('Adapter ID (blank for base)')
        r.addWidget(self.adapter,1)
        btn(r,'Propose',self.propose)
        btn(r,'Approve generation',self.generate,True)
        btn(r,'Reassess',lambda:self.start(self.s.evaluate))
        btn(r,'Keep preview',lambda:self.s.decide(True))
        btn(r,'Discard',lambda:self.s.decide(False))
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
        enabled={'New pair','Open session'}
        if s:
            st=s.state
            p=st['pending']
            enabled.update(['Export current','Ask','Compare','Open overlay'])
            if not p:
                enabled.add('Propose')
                if st['cursor']:enabled.add('Undo')
                if st['cursor']+1<len(st['versions']):enabled.add('Redo')
            else:
                enabled.add('Discard')
                if p['status']=='proposed':enabled.add('Approve generation')
                if p['status']=='preview':
                    enabled.add('Reassess')
                    if p.get('assessment'):enabled.add('Keep preview')
            for pic,path in zip(self.pics,[s.photo,s.current,s.path(p['candidate']) if p and 'candidate' in p else None]):pic.load(path)
            self.history.setPlainText('\n\n'.join(('You' if m['role']=='user' else 'Director')+'   '+m['content'] for m in st['chat']))
            self.history.verticalScrollBar().setValue(self.history.verticalScrollBar().maximum())
            self.note.setText((f"Photo face {p['face']} → stencil face {p['base_face']}   •   {p['adapter'] or 'base'}   •   {p['status']}   •   {p['objective']}\n"+
                p.get('assessment','Check ComfyUI history before another attempt.' if p['status']=='started' else 'Generation can change the whole face oval.')) if p else
                f"Revision {st['cursor']}   •   Compare first to give Qwen measurements. Ask sends text only.")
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
            self.s=Session(Path(name).parent)
            self.text.clear()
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
        w.finished.connect(self.finished)
        w.start()
    def finished(self):
        w=self.worker
        self.worker=None
        self.setEnabled(True)
        self.refresh()
        self.status.setText(w.error or str(w.result or 'Ready'))
        w.deleteLater()
    def ask(self):
        msg=self.text.text()
        self.text.clear()
        def work():
            self.s.talk(msg)
            return 'Reply saved.'
        self.start(work)
    def compare(self):
        def work():
            self.s.log('assistant',summary(self.s.compare(self.s.current)))
            return 'Geometry deviation relative to face width. Check the overlay before approving.'
        self.start(work)
    def overlay(self):
        import os
        p=self.s.current
        overlay=p.parent/(p.name+'-qa')/'comparison.png'
        if not overlay.exists():raise ValueError('Click Compare first.')
        os.startfile(str(overlay))
    def propose(self):
        args=(self.text.text(),self.face.value(),self.adapter.text().strip())
        self.start(lambda:self.s.propose(*args))
    def generate(self):
        if QMessageBox.question(self,'Approve one local FLUX job?',self.note.text()+'\nQueue one crop and preview the blended result?')==QMessageBox.Yes:
            self.start(lambda:self.s.generate(approved=True))
    def closeEvent(self,event):
        if self.worker:event.ignore()
        else:event.accept()

if __name__=='__main__':
    app=QApplication([])
    window=Studio()
    window.show()
    app.exec()
