"""Additive launcher for The Director 2.0. Preserves its existing editing logic."""
import sys
import time
from PySide6.QtCore import Qt,QTimer,QThread,Signal
from PySide6.QtWidgets import QApplication,QLabel,QFrame,QHBoxLayout,QVBoxLayout,QProgressBar,QMessageBox
from .__main__ import Studio,Worker
from .progress_state import ProgressState,TOTAL,elapsed_text,ticket_for,queue_status

class QueueProbe(QThread):
    observed=Signal(int,str)
    def __init__(self,folder,token,parent=None):
        super().__init__(parent)
        self.folder=folder
        self.token=token
    def run(self):
        self.observed.emit(self.token,queue_status(ticket_for(self.folder)))

class ProgressStudio(Studio):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('The Director 2.0 • Progress')
        self.progress_state=None
        self.started_at=0.
        self.token=0
        self.probe=None
        self.last_probe_at=0.
        self.panel=QFrame(self)
        self.panel.setStyleSheet('QFrame{background:#302034;border:1px solid #62455e;border-radius:9px;} QLabel{background:transparent;border:0;}')
        column=QVBoxLayout(self.panel)
        column.setContentsMargins(12,8,12,8)
        column.setSpacing(5)
        header=QHBoxLayout()
        self.phase=QLabel('Ready')
        self.phase.setStyleSheet('font-weight:bold;color:#ffc2e1')
        self.phase.setTextFormat(Qt.PlainText)
        self.clock=QLabel('Elapsed 00:00')
        header.addWidget(self.phase,1);header.addWidget(self.clock)
        column.addLayout(header)
        self.bar=QProgressBar()
        self.bar.setRange(0,TOTAL)
        self.bar.setValue(0)
        self.bar.setFormat('Ready')
        self.bar.setMinimumHeight(22)
        self.bar.setTextVisible(True)
        column.addWidget(self.bar)
        # Keep an animated activity indicator during long stages even when
        # the completed-milestone bar must remain stationary.
        self.activity=QProgressBar()
        self.activity.setRange(0,0)
        self.activity.setTextVisible(False)
        self.activity.setFixedHeight(5)
        self.activity.setStyleSheet('QProgressBar{background:#482e49;border:0;border-radius:2px;} QProgressBar::chunk{background:#e789bd;border-radius:2px;}')
        column.addWidget(self.activity)
        self.queue=QLabel('Stage progress, not an estimate of remaining time.')
        self.queue.setTextFormat(Qt.PlainText)
        self.queue.setWordWrap(True)
        self.queue.setStyleSheet('color:#e8c6db')
        column.addWidget(self.queue)
        self.layout().insertWidget(self.layout().count()-1,self.panel)
        self.panel.hide()
        self.timer=QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.tick)

    def bar_style(self,failed=False):
        return ('QProgressBar{background:#432e48;color:#fff3fa;border:1px solid #694969;'
                'border-radius:7px;text-align:center;font-weight:600;} QProgressBar::chunk{background:'
                +('#ad426c' if failed else '#da579f')+';border-radius:5px;}')

    def start(self,task):
        # Use the identical Director worker and task contract. Connect all
        # signals before starting so fast operations never skip setup.
        self.setEnabled(False)
        self.token+=1
        self.progress_state=ProgressState()
        self.started_at=time.monotonic()
        self.last_probe_at=0.
        self.status.setText('Working locally…')
        self.queue.setText('Waiting for progress from the current operation…')
        self.panel.show()
        self.render_progress()
        self.timer.start()
        w=self.worker=Worker()
        w.task=task
        w.error=''
        w.result=None
        w.progress.connect(self.stage)
        w.finished.connect(self.finished)
        w.start()

    def stage(self,message):
        if not self.worker:return
        self.status.setText(message)
        state=self.progress_state
        if state is None:return
        old=state.completed
        state.update(message)
        if state.watching_queue and old!=state.completed:
            self.queue.setText('Waiting for a confirmed ComfyUI job ID…')
            self.last_probe_at=0.
        elif not state.watching_queue:
            self.queue.setText('Actual workflow stages; duration varies by stage.')
        self.render_progress()

    def render_progress(self):
        state=self.progress_state
        if not state:return
        self.phase.setText(state.label)
        self.clock.setText('Elapsed '+elapsed_text(time.monotonic()-self.started_at))
        self.bar.setStyleSheet(self.bar_style(state.failed))
        if state.generation or not state.running:
            cap=TOTAL if state.generation else 1
            self.bar.setRange(0,cap)
            value=state.completed if state.generation else (0 if state.failed else 1)
            self.bar.setValue(value)
            self.bar.setFormat(f'{value} / {cap} stages completed' if state.generation else ('Stopped' if state.failed else 'Complete'))
        else:
            self.bar.setRange(0,0)
            self.bar.setFormat('Working…')
        self.activity.setVisible(state.running and state.generation)

    def tick(self):
        self.clock.setText('Elapsed '+elapsed_text(time.monotonic()-self.started_at))
        state=self.progress_state
        if state and state.watching_queue and self.probe is None and time.monotonic()-self.last_probe_at>=2.5:
            self.last_probe_at=time.monotonic()
            folder=self.s.folder if self.s else None
            worker=self.probe=QueueProbe(folder,self.token,self)
            worker.observed.connect(self.queue_observed)
            worker.finished.connect(self.probe_finished)
            worker.start()

    def queue_observed(self,token,message):
        if token==self.token and self.progress_state and self.progress_state.watching_queue:
            self.queue.setText(message)

    def probe_finished(self):
        worker=self.probe
        self.probe=None
        if worker:worker.deleteLater()

    def finished(self):
        w=self.worker
        if not w:return
        self.timer.stop()
        self.progress_state.finish(not bool(w.error))
        self.queue.setText('Operation stopped. Review the error below; an already-submitted job may still be running.' if w.error else 'Operation complete. Review the result above.')
        self.render_progress()
        super().finished()

    def closeEvent(self,event):
        # A queue read is short, but must finish before destroying its QThread.
        if self.probe is not None and self.probe.isRunning():
            event.ignore()
            self.status.setText('Finishing the current queue check. Please close again in a moment.')
        else:super().closeEvent(event)

def main():
    app=QApplication(sys.argv)
    window=ProgressStudio()
    window.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
