"""Local multimodal chat for Director 2.0. No generation occurs here."""
import base64
import http.client
import io
import json
import re
from .imaging import load,digest
from . import core

VISION_MODEL='qwen3-vl:4b'
MAX_EDGE=768

def encode_image(path):
    im=load(path)
    im.thumbnail((MAX_EDGE,MAX_EDGE))
    buf=io.BytesIO()
    im.save(buf,format='PNG')
    return base64.b64encode(buf.getvalue()).decode('ascii')

def vision_request(messages,structured=False):
    """Only connect to the installed loopback Ollama server."""
    body={'model':VISION_MODEL,'messages':messages,'stream':False,'keep_alive':0,
          'options':{'num_gpu':0,'num_ctx':8192,'num_predict':400,'temperature':0.15}}
    if structured:body['format']='json'
    connection=http.client.HTTPConnection('127.0.0.1',11434,timeout=300)
    try:
        connection.request('POST','/api/chat',json.dumps(body),{'Content-Type':'application/json'})
        response=connection.getresponse()
        data=json.loads(response.read(4*1024*1024))
        if response.status!=200:raise RuntimeError('Qwen vision: '+str(data.get('error',response.status)))
        msg=data['message']['content']
        if not isinstance(msg,str) or not msg.strip():
            raise RuntimeError('Qwen returned no visible response. Check model and local memory.')
        return msg.strip()
    finally:connection.close()

def visual_health():
    existing=core.health()
    conn=http.client.HTTPConnection('127.0.0.1',11434,timeout=3)
    try:
        conn.request('GET','/api/tags')
        r=conn.getresponse()
        data=json.loads(r.read())
        if r.status!=200:raise RuntimeError('Ollama returned HTTP '+str(r.status))
        installed=any(item.get('name')==VISION_MODEL for item in data.get('models',[]))
        return existing+'\n'+VISION_MODEL+(': installed' if installed else ': not listed; finish ollama pull '+VISION_MODEL)
    except Exception as exc:return existing+'\nVision model status unavailable: '+str(exc)
    finally:conn.close()

SYSTEM=('You are The Director, a careful artistic assistant for a hand engraver. Images are supplied in '
        'explicitly labeled order. Describe only visible artistic anatomy, linework, shapes, tonal differences, '
        'composition and obvious artifacts. Do not identify a person from an image or claim a likeness percentage. '
        'A stencil should preserve the supplied subject and pose, omit unwanted backgrounds, have legible contours '
        'and usable white negative space. Be concrete about locations and uncertain where details are ambiguous. '
        'Respect the artist’s intended style. Do not claim to have edited an image or invoked tools. '
        'The application requires artist approval for any actual correction. Keep advice concise.')

class VisionSession(core.Session):
    vision_enabled=True

    def images(self,include_candidate=True):
        entries=[('1. Original photograph',self.photo),('2. Current stencil',self.current)]
        p=self.state.get('pending')
        if include_candidate and p and p.get('status')=='preview':
            entries.append(('3. Proposed revision, not yet accepted',self.path(p['candidate'])))
        return entries

    def vision_messages(self,text,system=SYSTEM,include_candidate=True,history=True):
        entries=self.images(include_candidate)
        labels='\n'.join(name for name,_ in entries)
        # Images are attached only to the latest user message; no image payloads persist in chat.
        messages=[{'role':'system','content':system+' Measured diagnostics (not visual judgments): '+self.diagnostics()}]
        if history:
            for msg in self.state['chat'][-4:]:
                if msg.get('role') in ('user','assistant'):
                    messages.append({'role':msg['role'],'content':str(msg.get('content',''))[:1100]})
        messages.append({'role':'user','content':'Images in supplied order:\n'+labels+'\n\nArtist request: '+text,
                         'images':[encode_image(path) for _,path in entries]})
        return messages

    def talk(self,text):
        if not self.vision_enabled:return super().talk(text)
        answer=vision_request(self.vision_messages(text))
        self.log('user',text)
        # Advice about an unaccepted preview must not be reused on the old version.
        if self.state.get('pending') and self.state['pending'].get('status')=='preview':
            self.state.pop('last_advice',None)
        else:self.state['last_advice']={'text':answer,'base_sha256':digest(self.current)}
        return self.log('assistant',answer)

    def send(self,text,mode='whole',face=1,adapter='',strength=1.,box=None,seed=42,force=False):
        if not self.vision_enabled or force or core.FOLLOWUP.fullmatch(text.strip()):
            return super().send(text,mode,face,adapter,strength,box,seed,force)
        text=text.strip()
        if not text or len(text)>1000:raise ValueError('Enter 1–1000 characters.')
        # Keep explicit edit requests deterministic. Questions go to vision.
        # Less obvious phrasing is advice until artist presses Force edit.
        is_question=re.match(r'^(what|why|how|which|where|is|are|does|did|should|would|explain|tell me|describe|analyze|compare)\b',text.lower())
        if not is_question and core.EDIT.search(text) and not re.search(r'\b(what|why|how)\b',text.lower()):
            return super().send(text,mode,face,adapter,strength,box,seed,True)
        return self.talk(text)

    def visual_review(self):
        if not self.vision_enabled:raise ValueError('Select Qwen visual mode first.')
        p=self.state['pending']
        request=('Review original photo, current stencil and proposed revision. Compare the requested change and '
                 'whether visible contours and other relevant details improved or deteriorated. Point out any '
                 'new background, color, incorrect shapes, or excessive tonal fill. Recommend keep or reject '
                 'with uncertainty. Do not approve or change anything.') if p and p.get('status')=='preview' else (
                 'Compare original photo and current stencil visually. Identify the three most useful artistic '
                 'corrections, explain where they are and give a concise instruction for FLUX. Separate visible '
                 'facts from stylistic preferences. Do not assume a change is needed.')
        return self.talk(request)

    def draft_prompt(self):
        if not self.vision_enabled:raise ValueError('Select Qwen visual mode first.')
        p=self.state.get('pending')
        if not p or p.get('status')!='proposed':raise ValueError('Create a correction proposal first.')
        self.check_base(p)
        if p['mode']=='region':
            x,y,r,b=p['box']; im=load(self.current)
            scope=f'Artist selected rectangle at normalized left {x/im.width:.2f}, top {y/im.height:.2f}, right {r/im.width:.2f}, bottom {b/im.height:.2f}. Describe changes within that rectangle only.'
        elif p['mode']=='face':scope=f'Human face number {p["face"]}; the entire face oval can change. Preserve other visible features.'
        else:scope='Whole stencil; preserve everything outside the requested change in the prompt.'
        request=('Draft a short actionable FLUX instruction for the artist to review. Preserve the intent exactly; '
                 'do not add unrelated changes. Mention specific observed contours only if useful. Keep the '
                 'stencil monochrome with white background. Ignore the original background unless requested. '
                 'Return a JSON object with one field "instruction", 1–700 characters. '+scope+
                 '\nCurrent artist instruction: '+p['objective'])
        result=vision_request(self.vision_messages(request,include_candidate=False,history=False),structured=True)
        try:parsed=json.loads(result);instruction=parsed['instruction']
        except (ValueError,KeyError,TypeError):raise ValueError('Vision model did not return a usable draft; the original proposal is unchanged.')
        if not isinstance(instruction,str) or not 1<=len(instruction.strip())<=700:
            raise ValueError('Vision model returned an invalid draft; original proposal is unchanged.')
        # A draft never replaces a proposal until the artist selects it explicitly.
        self.log('assistant','Suggested FLUX wording (not yet applied): '+instruction.strip())
        return instruction.strip()
