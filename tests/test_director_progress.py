import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import json
from pathlib import Path
import pytest
from director_studio_v2.progress_state import ProgressState,elapsed_text,ticket_for,queue_status

def test_stages():
    p=ProgressState()
    assert not p.generation
    p.update('Preparing and verifying inputs…')
    assert p.generation and p.completed==0
    p.update('Checking the local ComfyUI graph and model…')
    assert p.completed==1
    p.update('Generating one candidate in ComfyUI… Check its console')
    assert p.completed==2 and p.watching_queue
    p.update('Candidate saved. Building the revision preview…')
    assert p.completed==3 and not p.watching_queue
    p.update('Comparing revision with the current stencil…')
    assert p.completed==4
    p.finish(True)
    assert p.completed==5 and not p.running

def test_failure_does_not_fake_completion():
    p=ProgressState()
    p.update('Generating one candidate in ComfyUI…')
    p.finish(False)
    assert p.completed==2 and p.failed and not p.watching_queue
    p.update('Comparing revision with the current stencil…')
    assert p.completed==2

def test_resume_and_chat():
    p=ProgressState()
    p.update('Collecting existing job…')
    assert p.watching_queue and p.completed==2 and p.collecting
    p.update('Checking the local ComfyUI graph and model…')
    assert p.completed==2
    q=ProgressState()
    q.finish(True)
    assert not q.generation and q.label=='Complete'

def test_elapsed():
    assert elapsed_text(0)=='00:00'
    assert elapsed_text(125.9)=='02:05'
    assert elapsed_text(3701)=='1:01:41'

def ticket_fixture(tmp_path):
    id_='a'*32
    data={'pending':{'id':id_,'job':'guided','status':'started'}}
    (tmp_path/'session.json').write_text(json.dumps(data))
    dir_=tmp_path/id_/'plan'/'generated'/'guided--base'
    dir_.mkdir(parents=True)
    return dir_/'prompt-id.txt'

def test_ticket(tmp_path):
    file=ticket_fixture(tmp_path)
    assert ticket_for(tmp_path) is None
    file.write_text('reliable-id')
    assert ticket_for(tmp_path)=='reliable-id'
    data=json.loads((tmp_path/'session.json').read_text())
    data['pending']['status']='preview'
    (tmp_path/'session.json').write_text(json.dumps(data))
    assert ticket_for(tmp_path) is None

def test_duplicate_tickets(tmp_path):
    file=ticket_fixture(tmp_path);file.write_text('one')
    other=file.parent.parent/'guided--another'
    other.mkdir();(other/'prompt-id.txt').write_text('two')
    assert ticket_for(tmp_path) is None

def test_no_matching_id_no_inference():
    data={'queue_running':[[0,'other-job']], 'queue_pending':[]}
    msg=queue_status('ours',lambda p:data if p=='/queue' else {})
    assert 'waiting for status' in msg

def test_server_states():
    for k,word in [('queue_running','running'),('queue_pending','queued')]:
        queue={'queue_running':[], 'queue_pending':[]}
        queue[k]=[[0,'ours',{},{}]]
        msg=queue_status('ours',lambda p:queue)
        assert word in msg
    for status,word in [('success','success'),('error','error')]:
        msg=queue_status('ours',lambda p:{'queue_running':[],'queue_pending':[]} if p=='/queue' else {'ours':{'status':{'status_str':status}}})
        assert word in msg

def test_network_failure():
    def fail(_):raise ConnectionRefusedError('local server unreachable')
    assert 'unavailable' in queue_status('ours',fail)
    assert 'confirmed' in queue_status(None,lambda p:pytest.fail('no ticket, no server request'))

def test_gui(monkeypatch):
    from PySide6.QtWidgets import QApplication,QMessageBox
    from director_studio_v2.progress_app import ProgressStudio
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox,'warning',lambda *a:None)
    w=ProgressStudio()
    w.show()
    def work():
        w.worker.progress.emit('Preparing and verifying inputs…')
        w.worker.progress.emit('Checking the local ComfyUI graph and model…')
        w.worker.progress.emit('Generating one candidate in ComfyUI…')
        w.worker.progress.emit('Candidate saved. Building the revision preview…')
        w.worker.progress.emit('Comparing revision with the current stencil…')
        return 'Fixture complete'
    w.start(work)
    assert w.panel.isVisible()
    assert w.timer.isActive()
    w.worker.wait(3000)
    app.processEvents()
    assert w.bar.value()==5 and w.bar.maximum()==5
    assert not w.activity.isVisible()
    assert not w.timer.isActive()
    def fail():
        w.worker.progress.emit('Generating one candidate in ComfyUI…')
        raise ValueError('fixture failure')
    w.start(fail)
    w.worker.wait(3000)
    app.processEvents()
    assert w.bar.value()==2 and w.progress_state.failed
    assert 'stopped' in w.phase.text()
    w.start(lambda:'ordinary chat finished')
    w.worker.wait(3000)
    app.processEvents()
    assert w.bar.value()==1 and w.bar.maximum()==1
    w.close()
