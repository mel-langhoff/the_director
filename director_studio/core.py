import json, subprocess, uuid, http.client, re, shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'outputs'/'director'
MAKEUP=ROOT.parent/'makeup_department'
BACK=ROOT.parent/'backstage'

def read(p):
    return json.loads(p.read_text('utf8'))

def write(p,data):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False),'utf8')
    tmp.replace(p)

def ask(messages):
    c=http.client.HTTPConnection('127.0.0.1',11434,timeout=150)
    try:
        c.request('POST','/api/chat',json.dumps(dict(model='qwen2.5:1.5b',messages=messages,
            stream=False,keep_alive=0,options=dict(num_gpu=0,num_ctx=4096,temperature=0.1))),
            {'Content-Type':'application/json'})
        r=c.getresponse()
        body=json.loads(r.read())
        if r.status!=200: raise RuntimeError(body.get('error',str(r.status)))
        return body['message']['content']
    finally:c.close()

def run(*args):
    exe=MAKEUP/'.venv/Scripts/python.exe'
    if not exe.exists():raise FileNotFoundError(exe)
    r=subprocess.run([str(exe),'-X','utf8','-m','makeup_department.workflow_cli',*map(str,args)],
        cwd=MAKEUP,capture_output=True,encoding='utf8',errors='replace',timeout=2000)
    if r.returncode:raise RuntimeError((r.stderr or r.stdout)[-1800:])

def summary(report):
    lines=[]
    for p in report['pairs']:
        scores=p.get('feature_rms_face_width',{})
        features=sorted(scores.items(),key=lambda kv:-kv[1])
        lines.append(f"Photo {p['source_face']} → stencil {p['candidate_face']}   "+
            (f"Overall {p['geometry_rms_face_width']:.2%}   "+' · '.join(f'{k} {v:.2%}' for k,v in features[:3])
             if features else 'Unscorable'))
    return report['status']+'\n'+'\n'.join(lines)+f"\nUnmatched photo {report['unmatched_source']} / stencil {report['unmatched_candidate']}"

def delta(old,new,face):
    def score(r):
        if r['unmatched_source'] or r['unmatched_candidate']:return
        return next((p.get('geometry_rms_face_width') for p in r['pairs'] if p['source_face']==face),None)
    a,b=score(old),score(new)
    if a is None or b is None:return 'Manual review required. Correspondence incomplete.'
    return f'Face {face} · RMS as share of face width {a:.2%} → {b:.2%} ({(b-a)*100:+.2f} percentage points). Verify visually.'

class Session:
    @classmethod
    def create(cls,photo,stencil):
        folder=HOME/uuid.uuid4().hex
        folder.mkdir(parents=True)
        def copy(path,name):
            dest=folder/(name+Path(path).suffix.lower())
            shutil.copyfile(path,dest)
            return dest.name
        write(folder/'session.json',dict(photo=copy(photo,'photo'),versions=[copy(stencil,'original')],
              cursor=0,chat=[],pending=None))
        return cls(folder)

    def __init__(self,folder):
        self.folder=Path(folder).resolve()
        self.state=read(self.folder/'session.json')
        self.photo=self.path(self.state['photo'])

    def path(self,name):
        p=(self.folder/name).resolve()
        if not p.is_relative_to(self.folder):raise ValueError('Invalid session path')
        return p

    @property
    def current(self):return self.path(self.state['versions'][self.state['cursor']])

    def save(self):write(self.folder/'session.json',self.state)

    def log(self,role,msg):
        self.state['chat'].append(dict(role=role,content=msg))
        self.save()
        return msg

    def compare(self,image):
        out=image.parent/(image.name+'-qa')
        if not (out/'comparison.json').exists():run('compare',self.photo,image,'--out',out)
        return read(out/'comparison.json')

    def talk(self,text):
        if not text.strip():raise ValueError('Type a question.')
        report=self.current.parent/(self.current.name+'-qa')/'comparison.json'
        context=summary(read(report)) if report.exists() else 'No current measurements.'
        system='You advise an engraver. Text only. You cannot see images or edit them. Treat geometry as uncertain RMS relative to face width, never identity. Current measurements: '+context
        answer=ask([dict(role='system',content=system),*self.state['chat'][-6:],dict(role='user',content=text)])
        self.log('user',text)
        return self.log('assistant',answer)

    def propose(self,text,face,adapter):
        if self.state['pending']:raise ValueError('Finish or discard the open proposal.')
        if not text.strip() or len(text)>600:raise ValueError('Enter a direction of 1–600 characters.')
        if adapter and not re.fullmatch('[A-Za-z0-9-]+',adapter):raise ValueError('Check the adapter ID.')
        r=self.compare(self.current)
        pair=next((p for p in r['pairs'] if p['source_face']==face and 'geometry_rms_face_width' in p),None)
        if not pair:raise ValueError('No measurable match for this face. Inspect the comparison.')
        self.state['pending']=dict(action='refine',region='face',face=face,base_face=pair['candidate_face'],
            objective=text,adapter=adapter,base=self.state['versions'][self.state['cursor']],status='proposed',id=uuid.uuid4().hex)
        self.save()

    def generate(self,approved=False):
        p=self.state['pending']
        if approved is not True or not p or p['status']!='proposed' or self.path(p['base'])!=self.current:
            raise ValueError('A current proposal needs explicit approval.')
        work=self.path(p['id'])
        work.mkdir()
        p['status']='started'
        self.save()
        plan=work/'plan'
        run('plan',self.photo,'--out',plan,'--seed',42)
        jobs=read(plan/'jobs.json')
        job=f"face-{p['face']:02d}"
        item=next(j for j in jobs['jobs'] if j['id']==job)
        item['prompt']+=' Artist direction for this face: '+p['objective']
        write(plan/'jobs.json',jobs)
        args=['generate',plan,job,'--backstage',BACK]
        if p['adapter']:args+=['--adapter',p['adapter']]
        run(*args,'--submit')
        donors=list((plan/'generated').glob(job+'--*/candidate.png'))
        if len(donors)!=1:raise ValueError('Check the generated crop folder.')
        donor=self.compare_crop(donors[0],work)
        run('refine',self.photo,self.current,donor,'--faces',p['face'],p['base_face'],1,'--binary','--out',work/'blend')
        candidate=work/'blend/refined.png'
        p.update(status='preview',candidate=candidate.relative_to(self.folder).as_posix())
        self.save()
        return self.evaluate()

    def compare_crop(self,image,work):
        out=work/'crop-map'
        run('plan',image,'--out',out)
        if read(out/'map/face_map.json')['face_count']!=1:raise ValueError('Expected one face in the generated crop.')
        return out/'map'

    def evaluate(self):
        p=self.state['pending']
        report=self.compare(self.path(p['candidate']))
        msg=delta(self.compare(self.current),report,p['face'])
        p['assessment']=msg
        self.save()
        return msg

    def decide(self,accept):
        p=self.state['pending']
        if not p:raise ValueError('No proposal.')
        if accept:
            if p['status']!='preview' or not p.get('assessment') or not self.path(p['candidate']).is_file():
                raise ValueError('Reassess the candidate first.')
            i=self.state['cursor']+1
            self.state['versions'][i:]=[p['candidate']]
            self.state['cursor']=i
        self.state.setdefault('decisions',[]).append(dict(**p,accepted=accept))
        self.state['pending']=None
        self.save()

    def move(self,n):
        i=self.state['cursor']+n
        if self.state['pending'] or not 0<=i<len(self.state['versions']):raise ValueError('Revision unavailable.')
        self.state['cursor']=i
        self.save()
