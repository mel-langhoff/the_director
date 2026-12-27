import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PIL import Image,ImageDraw,ImageChops
from director_studio_v2 import core
from director_studio_v2.guarded import GuardedSession
from director_studio_v2.imaging import load,digest
from director_studio_v2.guard_app import GuardStudio
from PySide6.QtWidgets import QApplication

BOX=(20,20,100,100)
@pytest.fixture
def session(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'HOME',tmp_path/'sessions')
    base=Image.new('RGB',(120,120),'white')
    ImageDraw.Draw(base).rectangle((40,40,70,70),fill='black')
    photo=Image.new('RGB',(180,120),(127,77,38)) # different aspect, not an issue for stencil-only
    base.save(tmp_path/'stencil.png')
    photo.save(tmp_path/'photo.png')
    return GuardedSession.create(tmp_path/'photo.png',tmp_path/'stencil.png')

def propose(s,mode='region'):
    s.propose('Simplify neck wrinkles',1,'',mode=mode,box=BOX)

def fake_engine(monkeypatch,kind):
    calls=[]
    def run(*args):
        calls.append(args)
        op,plan,job,*_=args
        assert op=='generate'
        data=core.read(plan/'jobs.json')['jobs'][0]
        assert job=='baseline' and data['references']==[]
        assert not (plan/'original.png').exists()
        assert list(data['asset_sha256'])==['current.png']
        assert digest(plan/'current.png')==data['asset_sha256']['current.png']
        if '--submit' not in args:return
        dest=plan/'generated'/'baseline--base'
        dest.mkdir(parents=True,exist_ok=True)
        im=load(plan/'current.png')
        if kind=='blackwhite':ImageDraw.Draw(im).rectangle((25,25,39,39),fill='white')
        elif kind=='color':im=Image.new('RGB',im.size,(135,70,30))
        elif kind=='gray':im=Image.new('RGB',im.size,(150,150,150))
        elif kind=='aspect':im=Image.new('RGB',(80,40),'white')
        im.save(dest/'candidate.png')
        (dest/'prompt-id.txt').write_text('test-ticket')
    monkeypatch.setattr(core,'run',run)
    return calls

@pytest.mark.parametrize('kind',['color','gray','aspect'])
@pytest.mark.parametrize('mode',['region','whole'])
def test_reject_before_blend(session,monkeypatch,kind,mode):
    calls=fake_engine(monkeypatch,kind)
    propose(session,mode)
    before=digest(session.current)
    msg=session.generate(True)
    p=session.state['pending']
    assert p['status']=='blocked' and 'Rejected' in msg
    assert not (session.path(p['id'])/'revision.png').exists()
    assert session.path(p['raw_candidate']).exists()
    assert digest(session.current)==before
    assert sum('--submit' in a for a in calls)==1
    with pytest.raises(ValueError):session.decide(True)
    session.decide(False)
    assert digest(session.current)==before

def test_good_region_and_reopen(session,monkeypatch):
    fake_engine(monkeypatch,'blackwhite')
    propose(session)
    base=load(session.current)
    session.generate(True)
    p=session.state['pending']
    assert p['status']=='preview'
    plan=session.path(p['id'])/'plan'
    assert load(plan/'current.png').tobytes()==base.crop(BOX).tobytes()
    candidate=load(session.path(p['candidate']))
    assert ImageChops.difference(base,candidate).getbbox() is not None
    assert all(base.getpixel((x,y))==candidate.getpixel((x,y)) for y in range(base.height) for x in range(base.width) if not (20<=x<100 and 20<=y<100))
    s=GuardedSession.open_saved(session.folder)
    s.decide(True)
    assert s.current.name=='revision.png'
    s.move(-1)
    assert s.current.name=='original.png'

def test_noop_warning_and_tamper(session,monkeypatch):
    fake_engine(monkeypatch,'noop')
    propose(session)
    assert 'Very little changed' in session.generate(True)
    p=session.state['pending']
    Image.new('RGB',(120,120),'black').save(session.path(p['candidate']))
    with pytest.raises(ValueError,match='changed'):session.evaluate()
    with pytest.raises(ValueError,match='changed'):session.decide(True)

def test_old_proposal_not_submitted(session,monkeypatch):
    propose(session)
    session.state['pending'].pop('edit_policy')
    session.save()
    calls=fake_engine(monkeypatch,'color')
    with pytest.raises(ValueError,match='old proposal'):session.generate(True)
    assert calls==[]
    session.decide(False)

def test_approval_and_resume(session,monkeypatch):
    calls=fake_engine(monkeypatch,'blackwhite')
    propose(session)
    with pytest.raises(ValueError):session.generate()
    assert not calls
    orig=core.run
    def fail(*a):
        orig(*a)
        if '--submit' in a:raise RuntimeError('connection lost')
    monkeypatch.setattr(core,'run',fail)
    with pytest.raises(RuntimeError):session.generate(True)
    assert session.state['pending']['status']=='started'
    monkeypatch.setattr(core,'run',orig)
    session.generate(True,resume=True)
    assert session.state['pending']['status']=='preview'

def test_gui_blocks_rejected_output(session,monkeypatch):
    app=QApplication.instance() or QApplication([])
    fake_engine(monkeypatch,'color')
    propose(session)
    session.generate(True)
    w=GuardStudio()
    w.s=session
    w.refresh()
    assert not w.buttons['Keep preview'].isEnabled()
    assert w.buttons['Discard'].isEnabled()
    assert 'Rejected output' in w.pics[2].text()
    w.close()
