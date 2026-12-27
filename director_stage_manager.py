"""Opt-in Director launcher. Install alongside the existing director_studio_v2 package."""
from pathlib import Path
import sys,os
from functools import wraps

stage=Path(__file__).resolve().parents[0].parent/'the_stage_manager'
if not (stage/'the_stage_manager/client.py').is_file():
    raise SystemExit('Install Stage Manager in the sibling the_stage_manager repository.')
sys.path.insert(0,str(stage))

from the_stage_manager.client import StageManagerClient
from director_studio_v2 import core,vision
from director_studio_v2.guarded import GuardedSession
from director_studio_v2.guard_app import GuardStudio
from PySide6.QtWidgets import QApplication,QFileDialog

def client():return StageManagerClient()

def wrap_chat(fn):
    @wraps(fn)
    def call(*args,**kwargs):
        c=client()
        job=c.acquire('Director','chat')
        try:
            result=fn(*args,**kwargs)
        except BaseException:
            # The remote call may have timed out while still running. Retain lease.
            raise
        c.finish(job['id'])
        return result
    return call

class ManagedSession(GuardedSession):
    def generate(self,approved=False,resume=False,progress=lambda msg:None):
        p=self.state.get('pending')
        if approved is not True or not p or p['status']!=('started' if resume else 'proposed'):
            raise ValueError('Approve a current proposal first.')
        if resume:
            # Do not acquire an unrelated new lease for an uncertain previous job.
            raise ValueError('For a previously interrupted job, inspect ComfyUI and the saved ticket. Use the original guarded launcher to collect it after accounting for the Stage Manager lease.')
        self.require_policy(p);self.check_base(p)
        progress('Requesting exclusive FLUX workload from Stage Manager…')
        c=client();job=c.acquire('Director','generation')
        try:
            result=super().generate(approved,resume,progress)
        except BaseException:
            pending=self.state.get('pending') or {}
            if pending.get('status')=='proposed':
                # GuardedSession resets to proposed only when preflight failed before submission.
                c.finish(job['id'])
            raise
        c.finish(job['id'])
        return result

class ManagedStudio(GuardStudio):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('The Director · Managed by Stage Manager')

    def create(self):
        paths=[]
        for label in ('Choose the original photo','Choose the matching stencil'):
            name=QFileDialog.getOpenFileName(self,label,'','Images (*.png *.jpg *.jpeg *.bmp *.webp)')[0]
            if not name:return
            paths.append(name)
        self.s=ManagedSession.create(*paths)
        self.s.vision_enabled=self.model.currentData();self.text.clear()

    def open_session(self):
        name=QFileDialog.getOpenFileName(self,'Open saved session',str(core.HOME),'Session (session.json)')[0]
        if name:
            self.s=ManagedSession.open_saved(Path(name).parent)
            self.s.vision_enabled=self.model.currentData();self.text.clear()

def main():
    # Require the shared service; do not silently bypass it.
    client().status()
    core.ask=wrap_chat(core.ask)
    vision.vision_request=wrap_chat(vision.vision_request)
    app=QApplication(sys.argv)
    window=ManagedStudio();window.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
