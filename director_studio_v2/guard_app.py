"""Additive Director launcher: preserves visual chat, progress and existing sessions."""
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication,QFileDialog
from .vision_app import VisionStudio
from .guarded import GuardedSession,POLICY
from .core import HOME

class GuardStudio(VisionStudio):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('The Director 2.1 • Stencil Guard')

    def create(self):
        files=[]
        for label in ('Choose the original photo','Choose the matching stencil'):
            path=QFileDialog.getOpenFileName(self,label,'','Images (*.png *.jpg *.jpeg *.bmp *.webp)')[0]
            if not path:return
            files.append(path)
        self.s=GuardedSession.create(*files)
        self.s.vision_enabled=self.model.currentData()
        self.text.clear()

    def open_session(self):
        name=QFileDialog.getOpenFileName(self,'Open saved session',str(HOME),'Session (session.json)')[0]
        if name:
            self.s=GuardedSession.open_saved(Path(name).parent)
            self.s.vision_enabled=self.model.currentData()
            self.text.clear()

    def refresh(self):
        super().refresh()
        if not self.s:return
        p=self.s.state.get('pending')
        if not p:
            self.note.setText(self.note.text()+' Stencil Guard: FLUX receives only the current stencil for rectangle and whole edits.')
            return
        if p['mode']=='face':
            return
        if p.get('edit_policy')!=POLICY:
            for name in ('Approve generation','Resume known job','Keep preview','Reassess','Edit proposal'):
                self.buttons[name].setEnabled(False)
            if hasattr(self,'draft'):self.draft.setEnabled(False)
            self.note.setText('Old proposal: click Discard, then send the instruction again. It may contain the photo reference.')
            self.pics[2].load(None)
        elif p['status']=='blocked':
            self.pics[2].load(None)
            self.pics[2].setText('Rejected output — not blended\nRaw result saved in Session files')
            self.note.setText(p['assessment']+' Click Discard to start a new correction.')
        else:
            self.note.setText(self.note.text()+'\nStencil-only FLUX input • original photo available to visual chat.')

    def region_selected(self,box):
        super().region_selected(box)
        if self.s and not self.s.state['pending']:
            self.status.setText(f'Selected rectangle {box}. Only the stencil crop will be sent for editing.')

    def finished(self):
        super().finished()
        if self.s and (self.s.state.get('pending') or {}).get('status')=='blocked':
            if getattr(self,'progress_state',None):
                self.phase.setText('Output rejected by Stencil Guard')
                self.queue.setText('Raw result saved. Nothing was blended or applied.')

def main():
    app=QApplication(sys.argv)
    window=GuardStudio()
    window.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
