import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from director_studio import core as c
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from director_studio.__main__ import Studio

def report(v=.02):
    return dict(status='within',pairs=[dict(source_face=1,candidate_face=1,geometry_rms_face_width=v,feature_rms_face_width={'jaw':v})],unmatched_source=[],unmatched_candidate=[])

@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])

@pytest.fixture
def session(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'HOME',tmp_path)
    im=QImage(128,128,QImage.Format_RGB32)
    im.fill(0xffffffff)
    src=tmp_path/'image.png'
    im.save(str(src))
    return c.Session.create(src,src)

@pytest.fixture
def engine(session,monkeypatch):
    calls=[]
    def fake(op,*args):
        calls.append(op)
        if op=='generate':
            plan=args[0]
            assert 'eyes' in c.read(plan/'jobs.json')['jobs'][0]['prompt']
            assert '--submit' in args
            p=plan/'generated/face-01--base'
            p.mkdir(parents=True)
            c.shutil.copyfile(session.photo,p/'candidate.png')
            return
        dest=args[args.index('--out')+1]
        dest.mkdir(parents=True)
        if op=='compare':c.write(dest/'comparison.json',report(.01 if args[1].name=='refined.png' else .02))
        if op=='plan':
            c.write(dest/'jobs.json',dict(jobs=[dict(id='face-01',prompt='guide')]))
            (dest/'map').mkdir()
            c.write(dest/'map/face_map.json',{'face_count':1})
        if op=='refine':c.shutil.copyfile(session.photo,dest/'refined.png')
    monkeypatch.setattr(c,'run',fake)
    return calls

def test_two_approvals(session,engine):
    s=session
    initial=s.current
    s.propose('eyes',1,'')
    with pytest.raises(ValueError):s.generate()
    with pytest.raises(ValueError):s.decide(True)
    assert engine==['compare']
    assert '-1.00' in s.generate(True)
    assert s.current==initial
    with pytest.raises(ValueError):s.generate(True)
    s.decide(True)
    assert s.current!=initial
    s=c.Session(s.folder)
    s.move(-1)
    assert s.current==initial
    s.move(1)
    assert s.current.name=='refined.png'
    assert engine.count('generate')==1

def test_reject(session,engine):
    session.propose('eyes',1,'')
    session.generate(True)
    session.decide(False)
    assert len(session.state['versions'])==1

def test_no_match(session,engine):
    with pytest.raises(ValueError):session.propose('eyes',2,'')
    assert 'generate' not in engine

def test_bad_adapter(session,engine):
    with pytest.raises(ValueError):session.propose('eyes',1,'../x')
    assert not engine

def test_missing():
    r=report()
    r['unmatched_source']=[2]
    assert 'Manual' in c.delta(report(),r,1)

def test_chat(session,engine,monkeypatch):
    session.compare(session.current)
    seen=[]
    monkeypatch.setattr(c,'ask',lambda m:seen.extend(m) or 'hello')
    session.talk('what changed?')
    assert 'jaw' in seen[0]['content']
    assert c.Session(session.folder).state['chat'][-1]['content']=='hello'

def test_gui(app,session,engine):
    w=Studio()
    w.s=session
    w.refresh()
    w.show()
    app.processEvents()
    assert not w.buttons['Approve generation'].isEnabled()
    w.text.setText('eyes')
    w.buttons['Propose'].click()
    w.worker.wait(3000)
    app.processEvents()
    assert w.buttons['Approve generation'].isEnabled()
    w.close()

def test_interrupted(session,engine,monkeypatch):
    session.propose('eyes',1,'')
    def fail(*a):raise RuntimeError('disconnect')
    monkeypatch.setattr(c,'run',fail)
    with pytest.raises(RuntimeError):session.generate(True)
    with pytest.raises(ValueError):c.Session(session.folder).generate(True)
