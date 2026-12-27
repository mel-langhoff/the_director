"""Visual chat launcher; reuses Director 2.0 and progress UI."""
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication,QComboBox,QLabel,QPushButton,QHBoxLayout,QFileDialog,QInputDialog,QMessageBox
from .progress_app import ProgressStudio
from .core import HOME
from .vision import VisionSession,visual_health

class VisionStudio(ProgressStudio):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('The Director • Visual Chat')
        self.buttons['Check services'].clicked.disconnect()
        self.buttons['Check services'].clicked.connect(lambda:self.safe(lambda:self.start(visual_health)))
        row=QHBoxLayout()
        row.addWidget(QLabel('Conversation model'))
        self.model=QComboBox()
        self.model.addItem('Qwen 3 VL 4B — visual',True)
        self.model.addItem('Qwen 2.5 1.5B — text only',False)
        row.addWidget(self.model,1)
        self.review=QPushButton('Visual review')
        self.review.clicked.connect(lambda:self.safe(self.review_images))
        row.addWidget(self.review)
        self.draft=QPushButton('Improve proposal with vision')
        self.draft.clicked.connect(lambda:self.safe(self.draft_request))
        row.addWidget(self.draft)
        self.layout().insertLayout(self.layout().count()-2,row)
        self.model.currentIndexChanged.connect(self.model_changed)
        self.drafting=False
        self.refresh()

    def model_changed(self,*_):
        if self.s:self.s.vision_enabled=self.model.currentData()
        self.refresh()

    def refresh(self):
        super().refresh()
        if not hasattr(self,'model'):return
        st=self.s.state if self.s else {}
        pending=st.get('pending')
        self.review.setEnabled(bool(self.s and self.model.currentData()))
        self.draft.setEnabled(bool(self.s and self.model.currentData() and pending and pending.get('status')=='proposed'))
        self.model.setEnabled(not bool(self.worker))

    def create(self):
        files=[]
        for label in ('Choose the original photo','Choose the matching stencil'):
            path=QFileDialog.getOpenFileName(self,label,'','Images (*.png *.jpg *.jpeg *.bmp *.webp)')[0]
            if not path:return
            files.append(path)
        self.s=VisionSession.create(*files)
        self.s.vision_enabled=self.model.currentData()
        self.text.clear()

    def open_session(self):
        path=QFileDialog.getOpenFileName(self,'Open saved session',str(HOME),'Session (session.json)')[0]
        if path:
            self.s=VisionSession.open_saved(Path(path).parent)
            self.s.vision_enabled=self.model.currentData()
            self.text.clear()

    def review_images(self):
        self.start(self.s.visual_review)

    def draft_request(self):
        self.drafting=True
        self.start(self.s.draft_prompt)

    def finished(self):
        worker=self.worker
        show_draft=self.drafting and worker is not None and not worker.error
        draft=worker.result if show_draft else None
        self.drafting=False
        super().finished()
        if draft:
            text,ok=QInputDialog.getMultiLineText(self,'Review proposed wording',
                         'Edit the suggested instruction. Accepting wording does not start generation.',draft)
            if ok:
                try:
                    self.s.edit_proposal(text)
                    self.refresh()
                    self.status.setText('Proposal wording updated. Approve generation when ready.')
                except ValueError as e:QMessageBox.warning(self,'Proposal unchanged',str(e))

def main():
    app=QApplication(sys.argv)
    window=VisionStudio()
    window.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
