"""Director 2.1 launcher with model handoffs, without changing existing source."""
from functools import wraps
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication,QFileDialog
from . import core,vision
from .guarded import GuardedSession
from .guard_app import GuardStudio
from .memory_coordinator import Coordinator

def install_chat_handoffs(coordinator):
    # Wrap the actual local LLM entry points, including text intent classification.
    # Only called in this launcher process; no changes to other launchers.
    def wrap(fn):
        if getattr(fn,'_memory_wrapped',False):return fn
        @wraps(fn)
        def call(*args,**kwargs):
            coordinator.before_chat()
            return fn(*args,**kwargs)
        call._memory_wrapped=True
        return call
    core.ask=wrap(core.ask)
    vision.vision_request=wrap(vision.vision_request)

class MemorySession(GuardedSession):
    coordinator=Coordinator()

    def generate(self,approved=False,resume=False,progress=lambda msg:None):
        p=self.state.get('pending')
        if approved is not True or not p or p['status']!=('started' if resume else 'proposed'):
            raise ValueError('A current proposal needs explicit approval.')
        self.require_policy(p)
        self.check_base(p)
        progress('Checking model memory before FLUX…')
        self.coordinator.before_flux(progress=progress)
        try:
            return super().generate(approved,resume,progress)
        finally:
            # Never cancel a job or mark an accepted/rejected preview failed over cleanup.
            try:self.coordinator.release_flux()
            except (OSError,ValueError,RuntimeError) as exc:
                self.log('assistant','Memory cleanup could not be confirmed: '+str(exc))

class MemoryStudio(GuardStudio):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('The Director 2.1 • Memory Coordinator')
        self.buttons['Check services'].setToolTip('Local model handoffs enabled. Use one AI client at a time.')

    def create(self):
        files=[]
        for label in ('Choose the original photo','Choose the matching stencil'):
            path=QFileDialog.getOpenFileName(self,label,'','Images (*.png *.jpg *.jpeg *.bmp *.webp)')[0]
            if not path:return
            files.append(path)
        self.s=MemorySession.create(*files)
        self.s.vision_enabled=self.model.currentData()
        self.text.clear()

    def open_session(self):
        name=QFileDialog.getOpenFileName(self,'Open saved session',str(core.HOME),'Session (session.json)')[0]
        if name:
            self.s=MemorySession.open_saved(Path(name).parent)
            self.s.vision_enabled=self.model.currentData()
            self.text.clear()

def main():
    install_chat_handoffs(MemorySession.coordinator)
    app=QApplication(sys.argv)
    window=MemoryStudio()
    window.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
