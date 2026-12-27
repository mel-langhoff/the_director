import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from PIL import Image
import base64, io, json
import pytest
from director_studio_v2 import vision as v, core
from director_studio_v2.vision_app import VisionStudio
from PySide6.QtWidgets import QApplication

@pytest.fixture
def session(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'HOME',tmp_path/'sessions')
    original=tmp_path/'original.png'
    stencil=tmp_path/'stencil.png'
    Image.new('RGB',(1024,512),'gray').save(original)
    Image.new('RGB',(1024,512),'white').save(stencil)
    return v.VisionSession.create(original,stencil)

def test_resize_and_order(session):
    m=session.vision_messages('Compare them.')
    assert m[-1]['role']=='user'
    assert len(m[-1]['images'])==2
    images=[Image.open(io.BytesIO(base64.b64decode(x))) for x in m[-1]['images']]
    assert images[0].size==(768,384)
    assert images[0].getpixel((0,0))==(128,128,128)
    assert images[1].getpixel((0,0))==(255,255,255)
    assert '1. Original photograph' in m[-1]['content'] and '2. Current stencil' in m[-1]['content']

def test_chat_saved_without_image_payload(session,monkeypatch):
    monkeypatch.setattr(v,'vision_request',lambda m,**kw:'Simplify the lower jaw.')
    session.talk('What can improve?')
    saved=core.read(session.folder/'session.json')
    assert saved['last_advice']['text']=='Simplify the lower jaw.'
    assert all('images' not in m for m in saved['chat'])
    session.send('Do that.')
    assert session.state['pending']['objective']=='Simplify the lower jaw.'
    assert session.state['pending']['status']=='proposed'

def test_preview_review_not_advice_for_old_base(session,monkeypatch):
    session.propose('Fix the neck',1,'')
    p=session.state['pending']
    Image.new('RGB',(64,64),'black').save(session.folder/'candidate.png')
    p.update(status='preview',candidate='candidate.png')
    session.save()
    def response(m,**kw):
        assert len(m[-1]['images'])==3
        assert '3. Proposed revision' in m[-1]['content']
        return 'Review the neck seam.'
    monkeypatch.setattr(v,'vision_request',response)
    session.visual_review()
    assert 'last_advice' not in session.state
    assert p['status']=='preview'

def test_direct_edit_still_proposes(session,monkeypatch):
    monkeypatch.setattr(v,'vision_request',lambda *a,**kw:pytest.fail('No visual inference needed'))
    session.send('Fix the eyes.')
    assert session.state['pending']['objective']=='Fix the eyes.'
    assert session.state['pending']['status']=='proposed'

def test_questions_use_vision(session,monkeypatch):
    monkeypatch.setattr(v,'vision_request',lambda m,**kw:'Compare the neckline.')
    session.send('How should I fix the wrinkles?')
    assert not session.state['pending']
    assert session.state['chat'][-1]['content']=='Compare the neckline.'

def test_draft_requires_explicit_changes(session,monkeypatch):
    session.send('Fix his neck.',mode='region',box=(60,60,200,200))
    def response(m,structured=False):
        assert structured
        assert 'rectangle' in m[-1]['content']
        assert len(m[-1]['images'])==2
        return json.dumps({'instruction':'Draw a smooth neck line.'})
    monkeypatch.setattr(v,'vision_request',response)
    draft=session.draft_prompt()
    assert draft=='Draw a smooth neck line.'
    assert session.state['pending']['objective']=='Fix his neck.'
    session.edit_proposal(draft)
    assert session.state['pending']['objective']==draft

def test_invalid_draft_preserves_request(session,monkeypatch):
    session.send('Fix his neck.')
    monkeypatch.setattr(v,'vision_request',lambda *a,**kw:'invalid response')
    with pytest.raises(ValueError):session.draft_prompt()
    assert session.state['pending']['objective']=='Fix his neck.'

def test_model_request_local_only(monkeypatch):
    sent={}
    class Response:
        status=200
        def read(self,*a):return b'{"message":{"content":"Visible lines"}}'
    class Connection:
        def __init__(self,host,port,timeout):
            assert (host,port)==('127.0.0.1',11434)
        def request(self,method,path,payload,headers):
            assert (method,path)==('POST','/api/chat')
            sent.update(json.loads(payload))
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(v.http.client,'HTTPConnection',Connection)
    assert v.vision_request([{'role':'user','content':'hi','images':['base64']}])=='Visible lines'
    assert sent['model']==v.VISION_MODEL and sent['keep_alive']==0
    assert sent['options']['num_gpu']==0

def test_existing_session_opens(session):
    opened=v.VisionSession.open_saved(session.folder)
    assert isinstance(opened,v.VisionSession)

def test_gui(session,monkeypatch):
    app=QApplication.instance() or QApplication([])
    w=VisionStudio();w.s=session;w.refresh();w.show();app.processEvents()
    assert w.review.isEnabled() and not w.draft.isEnabled()
    w.text.setText('Fix the eyes')
    w.buttons['Send'].click()
    w.worker.wait(3000);app.processEvents()
    assert w.draft.isEnabled()
    assert session.state['pending']['status']=='proposed'
    w.model.setCurrentIndex(1)
    assert not w.review.isEnabled()
    assert session.vision_enabled is False
    w.close()
