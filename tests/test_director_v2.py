import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import pytest
from PIL import Image, ImageDraw
from director_studio_v2 import core as c
from director_studio_v2.imaging import load,stats,blend_region,digest
from PySide6.QtWidgets import QApplication
from director_studio_v2.__main__ import Studio

def report(v=.02):
    return dict(status='within',pairs=[dict(source_face=1,candidate_face=1,geometry_rms_face_width=v,feature_rms_face_width={'jaw':v})],unmatched_source=[],unmatched_candidate=[])

@pytest.fixture
def session(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'HOME',tmp_path/'sessions')
    im=Image.new('RGB',(128,128),'white')
    ImageDraw.Draw(im).rectangle((30,30,80,80),fill='black')
    src=tmp_path/'image.png'
    im.save(src)
    return c.Session.create(src,src)

@pytest.fixture
def engine(session,monkeypatch):
    calls=[]
    def fake(op,*args):
        calls.append((op,args))
        if op=='generate':
            plan=args[0];job=args[1]
            j=next(j for j in c.read(plan/'jobs.json')['jobs'] if j['id']==job)
            if '--submit' not in args:return
            p=plan/'generated'/(job+'--base')
            p.mkdir(parents=True,exist_ok=True)
            (p/'prompt-id.txt').write_text('fixture-ticket')
            if j.get('source'):
                im=load(plan/j['source'])
                Image.new('RGB',im.size,'black').save(p/'candidate.png')
            else:load(session.photo).save(p/'candidate.png')
            return
        dest=args[args.index('--out')+1]
        dest.mkdir(parents=True)
        if op=='compare':c.write(dest/'comparison.json',report(.01 if args[1].name=='revision.png' else .02))
        if op=='plan':
            c.write(dest/'jobs.json',dict(jobs=[dict(id='face-01',prompt='guide')]))
            (dest/'map').mkdir()
            c.write(dest/'map/face_map.json',{'face_count':1})
        if op=='refine':c.shutil.copyfile(session.photo,dest/'refined.png')
    monkeypatch.setattr(c,'run',fake)
    return calls

def test_chat_to_whole_edit_without_model(session,engine,monkeypatch):
    monkeypatch.setattr(c,'ask',lambda *a,**k:pytest.fail('Direct edit needs no language model.'))
    session.send('Fix his eyes and preserve his expression')
    assert session.state['pending']['mode']=='whole'
    assert not engine
    with pytest.raises(ValueError):session.generate()
    before=session.current
    session.edit_proposal('Fix his muzzle')
    session.generate(True)
    assert before==session.current
    p=session.state['pending']
    plan=session.path(p['id'])/'plan'
    job=c.read(plan/'jobs.json')['jobs'][0]
    assert 'Fix his muzzle' in job['prompt']
    assert job['source']=='current.png' and job['references']==['original.png']
    assert all(digest(plan/k)==v for k,v in job['asset_sha256'].items())
    assert [x[0] for x in engine]==['generate','generate']
    assert sum('--submit' in args for _,args in engine)==1
    session.decide(True)
    assert session.current!=before
    session=c.Session(session.folder)
    session.move(-1)
    assert session.current==before
    session.move(1)
    assert session.current.name=='revision.png'

def test_question_does_not_propose(session,engine,monkeypatch):
    monkeypatch.setattr(c,'ask',lambda *a,**k:'Check the jaw.')
    session.send('How should I fix the eyes?')
    assert not session.state['pending']
    assert not engine

def test_ambiguous_model_classification(session,monkeypatch):
    monkeypatch.setattr(c,'ask',lambda *a,**k:'{"intent":"edit","region":"whatever","execute":true}')
    session.send('Less ink please.')
    assert session.state['pending']['objective']=='Less ink please.'
    assert session.state['pending']['status']=='proposed'

def test_selected_rectangle_protects_pixels(session,engine):
    box=[20,20,90,90]
    before=load(session.current)
    session.send('Make it cleaner',mode='region',box=box)
    session.generate(True)
    after=load(session.path(session.state['pending']['candidate']))
    assert before.size==after.size and before.tobytes()!=after.tobytes()
    for y in range(before.height):
        for x in range(before.width):
            if not (box[0]<=x<box[2] and box[1]<=y<box[3]):assert after.getpixel((x,y))==before.getpixel((x,y))
    session.decide(False)
    assert session.current.name=='original.png'

def test_region_aspect_guard():
    base=Image.new('RGB',(128,128))
    donor=Image.new('RGB',(128,64))
    with pytest.raises(ValueError,match='aspect'):blend_region(base,donor,(20,20,80,80))

def test_face_flow(session,engine):
    session.send('Refine the eyes',mode='face')
    assert session.state['pending']['base_face']==1
    session.generate(True)
    assert '-1.00' in session.state['pending']['assessment']
    assert any(op=='refine' for op,_ in engine)
    session.decide(True)

def test_unknown_face(session,engine):
    with pytest.raises(ValueError,match='No measurable'):session.send('Refine the eyes',mode='face',face=2)

def test_modified_inputs(session,engine):
    session.send('Fix the eyes')
    Image.new('RGB',(128,128),'black').save(session.current)
    with pytest.raises(ValueError,match='changed'):session.generate(True)
    assert not engine

def test_unknown_failure_no_retry(session,monkeypatch):
    session.send('Fix the eyes')
    def fail(*a):raise RuntimeError('server down')
    monkeypatch.setattr(c,'run',fail)
    with pytest.raises(RuntimeError):session.generate(True)
    assert session.state['pending']['status']=='proposed'
    assert session.state['pending']['preflight_attempts']
    with pytest.raises(ValueError):session.generate(True,resume=True)

def test_resume_saved_candidate(session,engine):
    session.send('Fix the eyes')
    orig=session.evaluate
    session.evaluate=lambda:(_ for _ in ()).throw(RuntimeError('assessment interrupted'))
    with pytest.raises(RuntimeError):session.generate(True)
    assert session.state['pending']['status']=='preview'
    session.evaluate=orig
    session.evaluate()
    session.decide(True)
    assert sum('--submit' in a for _,a in engine)==1

def test_resume_ticket(session,engine,monkeypatch):
    real=c.run
    def fail_after_submit(op,*args):
        real(op,*args)
        if op=='generate' and '--submit' in args:raise RuntimeError('connection lost')
    monkeypatch.setattr(c,'run',fail_after_submit)
    session.send('Fix the eyes')
    with pytest.raises(RuntimeError):session.generate(True)
    p=session.state['pending']
    plan=session.path(p['id'])/'plan'
    assert (plan/'generated/guided--base/prompt-id.txt').exists()
    resumed=[]
    def collect(op,*args):
        resumed.append((op,args))
        assert (plan/'generated/guided--base/prompt-id.txt').exists()
        # Real Makeup bridge returns cached output or waits for recorded prompt.
    monkeypatch.setattr(c,'run',collect)
    session.generate(True,resume=True)
    assert session.state['pending']['status']=='preview'

def test_candidate_modified(session,engine):
    session.send('Fix the eyes')
    session.generate(True)
    p=session.state['pending'];Image.new('RGB',(32,32)).save(session.path(p['candidate']))
    with pytest.raises(ValueError,match='Reassess'):session.decide(True)

def test_legacy_import(session,tmp_path):
    old=tmp_path/'legacy';old.mkdir()
    c.shutil.copyfile(session.photo,old/'photo.png')
    c.write(old/'session.json',dict(photo='photo.png',versions=['photo.png'],cursor=0,chat=[],pending=None))
    imported=c.Session.open_saved(old)
    assert imported.folder!=old and imported.state['schema_version']==2
    assert 'schema_version' not in c.read(old/'session.json')

def test_no_model_needed_for_region_validation(session):
    with pytest.raises(ValueError):session.send('fix',mode='region',box=[0,0,1,1])
    with pytest.raises(ValueError):session.send('fix',adapter='../bad')
    assert not session.state['pending']

def test_gui_send_creates_proposal(session,engine):
    app=QApplication.instance() or QApplication([])
    w=Studio();w.s=session;w.refresh();w.show();app.processEvents()
    assert not w.buttons['Approve generation'].isEnabled()
    w.text.setText('Fix the eyes')
    w.buttons['Send'].click()
    w.worker.wait(3000)
    app.processEvents()
    assert w.buttons['Approve generation'].isEnabled()
    assert not engine
    w.close()

def test_tonal_stats():
    a=Image.new('RGB',(20,20),'white')
    assert stats(a)['light']==1.0
    assert stats(a)['dark']==0.0

def test_followup_uses_current_advice(session,engine,monkeypatch):
    monkeypatch.setattr(c,'ask',lambda *a,**k:'Simplify the contour around the eyes.')
    session.send('How should I improve the stencil?')
    session.send('Do that.')
    assert session.state['pending']['objective']=='Simplify the contour around the eyes.'
    assert not engine
    session.decide(False)
    Image.new('RGB',(32,32)).save(session.current)
    with pytest.raises(ValueError,match='current revision'):session.send('Do that.')
