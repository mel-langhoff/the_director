"""Local, approval-gated conversation and image editing."""
import json, subprocess, uuid, http.client, re, shutil
from pathlib import Path
from .imaging import load, digest, stats, crops, blend_region, comparison_text, validate_region

ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'outputs'/'director_v2'
MAKEUP=ROOT.parent/'makeup_department'
BACK=ROOT.parent/'backstage'
MODEL = 'qwen3-vl:4b'

def read(p):
    return json.loads(p.read_text('utf8'))

def write(p,data):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False),'utf8')
    tmp.replace(p)

def ask(messages,structured=False):
    c=http.client.HTTPConnection('127.0.0.1',11434,timeout=150)
    body=dict(model=MODEL,messages=messages,stream=False,keep_alive=0,
              options=dict(num_gpu=0,num_ctx=4096,temperature=0.1))
    if structured:body['format']='json'
    try:
        c.request('POST','/api/chat',json.dumps(body),{'Content-Type':'application/json'})
        r=c.getresponse()
        data=json.loads(r.read())
        if r.status!=200:raise RuntimeError(data.get('error',str(r.status)))
        return data['message']['content']
    finally:c.close()

def run(*args):
    exe=MAKEUP/'.venv/Scripts/python.exe'
    if not exe.is_file():raise FileNotFoundError(f'Makeup Department environment missing: {exe}')
    r=subprocess.run([str(exe),'-X','utf8','-m','makeup_department.workflow_cli',*map(str,args)],
        cwd=MAKEUP,capture_output=True,encoding='utf8',errors='replace',timeout=2400)
    if r.returncode:raise RuntimeError((r.stderr or r.stdout)[-2600:] or f'Department exited {r.returncode}')
    return r.stdout

def health():
    lines=[]
    for path,label in [(MAKEUP/'.venv/Scripts/python.exe','Makeup environment'),
                       (MAKEUP/'makeup_department/backstage_bridge.py','Makeup 1.0 bridge'),
                       (MAKEUP/'models/face_landmarker.task','Human-face landmark model'),
                       (BACK/'flux_audition.py','Backstage workflow')]:
        lines.append(f"{label}: {'found' if path.is_file() else 'NOT FOUND'}")
    for port,path,label in [(11434,'/api/tags','Ollama'),(8188,'/system_stats','ComfyUI')]:
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            c.request('GET',path);r=c.getresponse();d=json.loads(r.read())
            ok=r.status==200 and isinstance(d,dict)
            lines.append(f"{label}: {'reachable' if ok else 'unexpected response'}")
            if label=='Ollama' and ok:lines.append(f"{MODEL}: "+('installed' if any(x.get('name')==MODEL for x in d.get('models',[])) else 'not listed'))
        except Exception as e:lines.append(f'{label}: unavailable ({type(e).__name__})')
        finally:c.close()
    lines.append('Checking services does not submit generation or validate GPU compatibility.')
    return '\n'.join(lines)

def summary(report):
    lines=[report['status']]
    for p in report['pairs']:
        features=sorted(p.get('feature_rms_face_width',{}).items(),key=lambda kv:-kv[1])
        if features:lines.append(f"Photo {p['source_face']} → stencil {p['candidate_face']}: RMS {p['geometry_rms_face_width']:.2%}; "+', '.join(f'{k} {v:.2%}' for k,v in features[:3]))
        else:lines.append(f"Face {p['source_face']}: unscorable")
    lines.append(f"Unmatched photo {report['unmatched_source']} / stencil {report['unmatched_candidate']}")
    return '\n'.join(lines)

def delta(old,new,face):
    def score(r):
        if r['unmatched_source'] or r['unmatched_candidate']:return None
        return next((p.get('geometry_rms_face_width') for p in r['pairs'] if p['source_face']==face),None)
    a,b=score(old),score(new)
    if a is None or b is None:return 'Manual review required. Correspondence incomplete.'
    return f'Face {face}: RMS as share of face width {a:.2%} → {b:.2%} ({(b-a)*100:+.2f} percentage points). Verify visually.'

# Direct artist commands do not require a language-model call. Questions and
# less obvious utterances are interpreted with a constrained local request.
FOLLOWUP=re.compile(r'^(?:please\s+)?(?:do that|apply that|apply (?:those|your|the) (?:suggestions|recommendations)|make those changes|go ahead|use your suggestion)[.!? ]*$',re.I)
EDIT=re.compile(r'\b(fix|correct|refine|remove|add|lighten|darken|simplify|redraw|edit|change|adjust|make|restore|reduce|increase|clean up|improve|preserve|keep|thicken|thin|sharpen|soften|replace)\b',re.I)
def intent(text):
    t=text.strip().lower()
    if re.match(r'^(what|why|how|which|where|is|are|does|did|should|would|explain|tell me|describe|analyze|compare)\b',t):
        return 'chat'
    if EDIT.search(t) and not re.search(r'\b(what|why|how)\b',t):return 'edit'
    try:
        raw=ask([{'role':'system','content':'Classify artist message. Return only JSON {"intent":"edit"} for a requested image modification, or {"intent":"chat"} for a question/discussion. Never execute.'},{'role':'user','content':text}],True)
        result=json.loads(raw)
        if isinstance(result,dict) and result.get('intent') in {'edit','chat'}:return result['intent']
    except (ValueError,RuntimeError,OSError,KeyError,TypeError):pass
    return 'chat'

WHOLE_PROMPT=("Edit only the current stencil in image 1. Image 2 is the original photograph of the same subject, "
              "for anatomy, expression, markings, text, pose and proportions. Preserve existing composition and "
              "untouched details. Make the requested artistic change with professional hand-engraving line work, "
              "black and white, deliberate contours, selective solid black and clean negative space. Do not introduce "
              "unrequested objects or text. Do not change viewpoint, crop or subject count. Artist direction: ")
def plan_whole(plan,photo,base,p):
    plan.mkdir()
    current,original=load(base),load(photo)
    if p['mode']=='region':current,original=crops(original,current,p['box'])
    current.save(plan/'current.png')
    original.save(plan/'original.png')
    job=dict(id='guided',source='current.png',references=['original.png'],prompt=WHOLE_PROMPT+p['objective'],
             seed=p['seed'],asset_sha256={x:digest(plan/x) for x in ('current.png','original.png')})
    write(plan/'jobs.json',dict(schema_version=1,mode='soft image-reference editing',jobs=[job]))
    return job

class Session:
    @classmethod
    def create(cls,photo,stencil):
        images=[load(photo),load(stencil)]
        folder=HOME/uuid.uuid4().hex
        folder.mkdir(parents=True)
        for im,name in zip(images,('photo.png','original.png')):im.save(folder/name)
        write(folder/'session.json',dict(schema_version=2,photo='photo.png',versions=['original.png'],cursor=0,
              chat=[],pending=None,decisions=[]))
        return cls(folder)

    @classmethod
    def open_saved(cls,folder):
        folder=Path(folder).resolve()
        data=read(folder/'session.json')
        if data.get('schema_version')==2:return cls(folder)
        # Copy legacy data so the old Director still opens unaffected.
        if data.get('pending'):raise ValueError('Finish or discard the pending 1.0 proposal in version 1.0 before importing.')
        target=HOME/uuid.uuid4().hex
        shutil.copytree(folder,target)
        data.update(schema_version=2)
        write(target/'session.json',data)
        return cls(target)

    def __init__(self,folder):
        self.folder=Path(folder).resolve()
        self.state=read(self.folder/'session.json')
        if self.state.get('schema_version')!=2:raise ValueError('Use Open session to import 1.0 sessions.')
        self.photo=self.path(self.state['photo'])

    def path(self,name):
        p=(self.folder/name).resolve()
        if not p.is_relative_to(self.folder):raise ValueError('Invalid session path')
        return p

    @property
    def current(self):return self.path(self.state['versions'][self.state['cursor']])

    def save(self):write(self.folder/'session.json',self.state)

    def log(self,role,msg):
        self.state['chat'].append(dict(role=role,content=str(msg)))
        self.save()
        return str(msg)

    def compare(self,image):
        out=image.parent/(image.name+'-qa')
        if not (out/'comparison.json').exists():run('compare',self.photo,image,'--out',out)
        return read(out/'comparison.json')

    def diagnostics(self):
        text=comparison_text(load(self.current),load(self.current))
        report=self.current.parent/(self.current.name+'-qa')/'comparison.json'
        if report.exists():text+='\n'+summary(read(report))
        return text

    def talk(self,text):
        system=('You advise a hand engraver. You receive text and measured diagnostics only. You cannot see the images. '
                'Do not claim to have edited them. Facial RMS is uncertain geometry, not identity or likeness. '
                'If asked to edit, the app must create an explicit proposal and the artist must approve it. Current diagnostics: '+self.diagnostics())
        answer=ask([dict(role='system',content=system),*self.state['chat'][-8:],dict(role='user',content=text)])
        self.state['last_advice']=dict(text=answer,base_sha256=digest(self.current))
        self.log('user',text)
        return self.log('assistant',answer)

    def send(self,text,mode='whole',face=1,adapter='',strength=1.,box=None,seed=42,force=False):
        text=text.strip()
        if not text or len(text)>1000:raise ValueError('Enter 1–1000 characters.')
        if FOLLOWUP.fullmatch(text) and not force:
            advice=self.suggestion()
            if len(advice)>1000:raise ValueError('Use the suggestion button to shorten the advice into a correction request.')
            self.propose(advice,face,adapter,mode,strength,box,seed)
            self.log('user',text)
            return self.log('assistant','I turned the latest advice into an editable proposal. Check its wording and approve generation when ready.')
        if force or intent(text)=='edit':
            self.propose(text,face,adapter,mode,strength,box,seed)
            self.log('user',text)
            return self.log('assistant','Correction proposal ready. Review the scope, then approve one generation. No image has changed yet.')
        return self.talk(text)

    def suggestion(self):
        advice=self.state.get('last_advice')
        if not advice or advice['base_sha256']!=digest(self.current):raise ValueError('Ask for advice about the current revision first.')
        return advice['text']

    def propose(self,text,face,adapter,mode='whole',strength=1.,box=None,seed=42):
        if self.state['pending']:raise ValueError('Discard or finish the existing proposal before starting another.')
        if not isinstance(text,str) or not 1<=len(text.strip())<=1000:raise ValueError('Enter a direction of 1–1000 characters.')
        if adapter and not re.fullmatch('[A-Za-z0-9-]+',adapter):raise ValueError('Invalid adapter ID.')
        if mode not in {'whole','region','face'}:raise ValueError('Unsupported scope.')
        if not .1<=strength<=1.5 or type(seed) is not int or not 0<=seed<2**31:raise ValueError('Invalid strength or seed.')
        info=dict(mode=mode,objective=text.strip(),adapter=adapter,strength=strength,seed=seed,
                  base=self.state['versions'][self.state['cursor']],base_sha256=digest(self.current),
                  photo_sha256=digest(self.photo),status='proposed',id=uuid.uuid4().hex)
        if mode=='face':
            r=self.compare(self.current)
            pair=next((p for p in r['pairs'] if p['source_face']==face and 'geometry_rms_face_width' in p),None)
            if not pair:raise ValueError('No measurable human face match. Try whole-stencil or select a region.')
            info.update(face=face,base_face=pair['candidate_face'])
        elif mode=='region':
            crops(load(self.photo),load(self.current),box)
            info['box']=list(box)
        self.state['pending']=info
        self.save()

    def edit_proposal(self,text):
        p=self.state['pending']
        if not p or p['status']!='proposed':raise ValueError('No editable proposal.')
        if not 1<=len(text.strip())<=1000:raise ValueError('Enter 1–1000 characters.')
        p['objective']=text.strip()
        self.save()

    def check_base(self,p):
        if self.path(p['base'])!=self.current or digest(self.current)!=p['base_sha256'] or digest(self.photo)!=p['photo_sha256']:
            raise ValueError('The input images changed since the proposal. Discard and create a new one.')

    def create_plan(self,p,plan):
        if p['mode']!='face':
            return plan_whole(plan,self.photo,self.current,p)['id']
        run('plan',self.photo,'--out',plan,'--seed',p['seed'])
        jobs=read(plan/'jobs.json')
        job=f"face-{p['face']:02d}"
        item=next(j for j in jobs['jobs'] if j['id']==job)
        item['prompt']+=' Artist direction for this face: '+p['objective']
        write(plan/'jobs.json',jobs)
        return job

    def generate(self,approved=False,resume=False,progress=lambda msg:None):
        p=self.state['pending']
        if approved is not True or not p or p['status']!=('started' if resume else 'proposed'):
            raise ValueError('A current proposal needs explicit approval.')
        self.check_base(p)
        progress('Preparing and verifying inputs…')
        work=self.path(p['id'])
        plan=work/'plan'
        if resume:
            if not p.get('job'):raise ValueError('No completed plan. Inspect outputs and discard if needed.')
            job=p['job']
            runs=list((plan/'generated').glob(job+'--*'))
            if len(runs)!=1 or not any((runs[0]/name).is_file() for name in ('prompt-id.txt','candidate.png')):
                raise ValueError('No confirmed prompt ticket or candidate. Check ComfyUI history; no retry was submitted.')
        else:
            work.mkdir()
            p['status']='started'
            self.save()
        try:
            if not resume:
                job=self.create_plan(p,plan)
                p['job']=job
                self.save()
            args=['generate',plan,job,'--backstage',BACK,'--strength',p['strength']]
            if p['adapter']:args+=['--adapter',p['adapter']]
            progress('Checking the local ComfyUI graph and model…')
            run(*args)
        except Exception as exc:
            if not resume:
                # No submission was attempted. Preserve the failed plan for inspection.
                p.setdefault('preflight_attempts',[]).append(p['id'])
                p.update(status='proposed',id=uuid.uuid4().hex)
                p.pop('job',None)
                self.save()
                raise RuntimeError('Preflight failed before any generation was submitted. Correct the issue and approve again. '+str(exc)) from exc
            raise
        progress('Collecting existing job…' if resume else 'Generating one candidate in ComfyUI… Check its console for sampler progress.')
        run(*args,'--submit')
        donors=list((plan/'generated').glob(job+'--*/candidate.png'))
        if len(donors)!=1:raise ValueError('Check the generated candidate folder.')
        progress('Candidate saved. Building the revision preview…')
        donor=donors[0];candidate=work/'revision.png'
        if not candidate.exists():
            if p['mode']=='face':
                crop=work/'crop-map'
                if not (crop/'map/face_map.json').exists():run('plan',donor,'--out',crop)
                if read(crop/'map/face_map.json')['face_count']!=1:raise ValueError('Exactly one human face must be detected in the generated crop. The raw candidate is saved in the plan.')
                blend=work/'blend'
                if not (blend/'refined.png').exists():
                    run('refine',self.photo,self.current,crop/'map','--faces',p['face'],p['base_face'],1,'--binary','--out',blend)
                load(blend/'refined.png').save(candidate)
            elif p['mode']=='region':
                blend_region(load(self.current),load(donor),p['box']).save(candidate)
            else:load(donor).save(candidate)
        p.update(status='preview',candidate=candidate.relative_to(self.folder).as_posix())
        self.save()
        progress('Comparing revision with the current stencil…')
        msg=self.evaluate()
        self.log('assistant','A new candidate was generated. Review the preview and choose Keep or Reject. '+msg)
        return msg

    def evaluate(self):
        p=self.state['pending']
        if not p or p['status']!='preview':raise ValueError('No candidate to compare.')
        self.check_base(p)
        candidate=self.path(p['candidate'])
        msg=comparison_text(load(self.current),load(candidate))
        if p['mode']=='face':
            try:msg+='\n'+delta(self.compare(self.current),self.compare(candidate),p['face'])
            except (RuntimeError,OSError,ValueError,KeyError,TypeError) as e:msg+='\nFacial QA unavailable; manual review required: '+str(e)[:300]
        p['assessment']=msg
        p['candidate_sha256']=digest(candidate)
        self.save()
        return msg

    def decide(self,accept):
        p=self.state['pending']
        if not p:raise ValueError('No proposal.')
        if accept:
            self.check_base(p)
            if p['status']!='preview' or not p.get('assessment') or digest(self.path(p['candidate']))!=p.get('candidate_sha256'):
                raise ValueError('Reassess candidate first.')
            i=self.state['cursor']+1
            self.state['versions'][i:]=[p['candidate']]
            self.state['cursor']=i
        self.state.setdefault('decisions',[]).append(dict(**p,accepted=accept))
        self.state['pending']=None
        self.save()
        self.log('assistant','Revision kept.' if accept else 'Proposal discarded. Current stencil unchanged.')

    def move(self,n):
        i=self.state['cursor']+n
        if self.state['pending'] or not 0<=i<len(self.state['versions']):raise ValueError('Revision unavailable.')
        self.state['cursor']=i
        self.save()
