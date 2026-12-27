import pytest
from director_studio_v2.memory_coordinator import Coordinator

class Fake:
    def __init__(self):
        self.loaded={'qwen3-vl:4b'}
        self.calls=[]
        self.busy=False
        self.stuck=False
        self.time=0
        self.release=0
    def __call__(self,port,path,body=None):
        self.calls.append((port,path,body))
        if path=='/api/ps':return {'models':[{'name':m} for m in self.loaded]}
        if path=='/api/generate':
            assert body['keep_alive']==0
            if not self.stuck:self.loaded.remove(body['model'])
            return {}
        if path=='/queue':return {'queue_running':[1] if self.busy else [],'queue_pending':[]}
        if path=='/free':self.release+=1;return {}
        raise AssertionError(path)
    def sleep(self,n):self.time+=n
    def coordinator(self):return Coordinator(self,lambda:self.time,self.sleep)

def test_unload_before_flux():
    f=Fake();f.coordinator().before_flux()
    assert not f.loaded
    assert f.calls[-1][1]=='/api/ps'

def test_timeout_blocks():
    f=Fake();f.stuck=True
    with pytest.raises(RuntimeError,match='still unloading'):f.coordinator().before_flux(timeout=3)

def test_unrelated_models_untouched():
    f=Fake();f.loaded.add('other:latest')
    with pytest.raises(RuntimeError,match='Other Ollama'):f.coordinator().before_flux()
    assert all(path!='/api/generate' for _,path,_ in f.calls)

def test_no_free_when_running():
    f=Fake();f.busy=True
    with pytest.raises(RuntimeError,match='running or queued'):f.coordinator().before_chat()
    assert 'skipped' in f.coordinator().release_flux()
    assert f.release==0

def test_release_when_idle():
    f=Fake();f.coordinator().before_chat()
    assert f.release==1 and f.time==2

def test_invalid_queue_not_unloaded():
    calls=[]
    def call(port,path,body=None):
        calls.append(path);return {}
    with pytest.raises(RuntimeError,match='Unexpected'):Coordinator(call).before_chat()
    assert calls==['/queue']

def test_unreachable_services():
    def call(*args):raise ConnectionRefusedError()
    c=Coordinator(call)
    assert 'no loaded' in c.before_flux()
    assert 'not reachable' in c.before_chat()

def test_pending_not_released():
    calls=[]
    def call(port,path,body=None):
        calls.append(path)
        return {'queue_running':[],'queue_pending':[1]}
    assert 'skipped' in Coordinator(call).release_flux()
    assert calls==['/queue']

def test_launcher_wraps_both_chat_paths(monkeypatch):
    from director_studio_v2 import core,vision
    from director_studio_v2.memory_app import install_chat_handoffs
    events=[]
    class C:
        def before_chat(self):events.append('release flux')
    monkeypatch.setattr(core,'ask',lambda *a,**k:events.append('text'))
    monkeypatch.setattr(vision,'vision_request',lambda *a,**k:events.append('vision'))
    install_chat_handoffs(C())
    install_chat_handoffs(C()) # no duplicate wrap
    core.ask([])
    vision.vision_request([])
    assert events==['release flux','text','release flux','vision']

def test_generation_handoff_order(tmp_path,monkeypatch):
    from director_studio_v2 import core
    from director_studio_v2.guarded import GuardedSession
    from director_studio_v2.memory_app import MemorySession
    from PIL import Image
    events=[]
    class C:
        def before_flux(self,**kwargs):events.append('release qwen')
        def release_flux(self):events.append('release flux')
    monkeypatch.setattr(core,'HOME',tmp_path/'sessions')
    monkeypatch.setattr(MemorySession,'coordinator',C())
    p=tmp_path/'image.png';Image.new('RGB',(80,80),'white').save(p)
    s=MemorySession.create(p,p);s.propose('Fix the lines',1,'')
    monkeypatch.setattr(GuardedSession,'generate',lambda *a,**k:events.append('generate') or 'ok')
    with pytest.raises(ValueError):s.generate()
    assert not events
    assert s.generate(True)=='ok'
    assert events==['release qwen','generate','release flux']

def test_handoff_failure_never_generates(tmp_path,monkeypatch):
    from director_studio_v2 import core
    from director_studio_v2.guarded import GuardedSession
    from director_studio_v2.memory_app import MemorySession
    from PIL import Image
    class C:
        def before_flux(self,**kwargs):raise RuntimeError('still unloading')
    monkeypatch.setattr(core,'HOME',tmp_path/'sessions')
    monkeypatch.setattr(MemorySession,'coordinator',C())
    p=tmp_path/'image.png';Image.new('RGB',(80,80),'white').save(p)
    s=MemorySession.create(p,p);s.propose('Fix the lines',1,'')
    monkeypatch.setattr(GuardedSession,'generate',lambda *a,**k:pytest.fail('Should not generate'))
    with pytest.raises(RuntimeError,match='still unloading'):s.generate(True)
    assert s.state['pending']['status']=='proposed'
