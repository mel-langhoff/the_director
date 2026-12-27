"""Progress based on Director stage events and read-only local queue status."""
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
import http.client
import json
import re

STAGES=(
    ('Preparing and verifying inputs', 'Preparing inputs'),
    ('Checking the local ComfyUI graph', 'Checking graph and model'),
    ('Generating one candidate in ComfyUI', 'Generating in ComfyUI'),
    ('Candidate saved.', 'Building the preview'),
    ('Comparing revision', 'Assessing the revision'),
)
TOTAL=len(STAGES)

def elapsed_text(seconds):
    seconds=max(0,int(seconds))
    h,rest=divmod(seconds,3600)
    m,s=divmod(rest,60)
    return f'{h}:{m:02}:{s:02}' if h else f'{m:02}:{s:02}'

@dataclass
class ProgressState:
    completed:int=0
    phase:str='Working locally'
    generation:bool=False
    running:bool=True
    failed:bool=False
    collecting:bool=False

    def update(self,message):
        if not self.running:return
        # Stage numbers report completed milestones, never sampler estimates.
        if message.startswith('Collecting existing job'):
            self.generation=True
            self.collecting=True
            self.completed=max(self.completed,2)
            self.phase='Collecting existing ComfyUI job'
            return
        for i,(prefix,label) in enumerate(STAGES):
            if message.startswith(prefix):
                if not self.generation or i>=self.completed:
                    self.generation=True
                    self.completed=i
                    self.phase=label
                return
        if not self.generation:self.phase=message.rstrip('….')

    @property
    def watching_queue(self):
        return self.running and self.generation and self.completed==2

    def finish(self,ok):
        self.running=False
        self.failed=not ok
        if ok:
            if self.generation:self.completed=TOTAL
            self.phase='Complete'
        else:self.phase='Operation stopped'

    @property
    def label(self):
        if self.generation:
            if self.running:return f'Stage {min(TOTAL,self.completed+1)} of {TOTAL} · {self.phase}'
            return f'{self.phase} · {self.completed} of {TOTAL} stages completed'
        return self.phase

def ticket_for(session_folder):
    """Find only the exact current proposal's saved ticket. Never infer it from the queue."""
    if not session_folder:return None
    folder=Path(session_folder).resolve()
    try:
        state=json.loads((folder/'session.json').read_text('utf8'))
        p=state.get('pending')
        if not isinstance(p,dict) or p.get('status')!='started':return None
        id_,job=p.get('id',''),p.get('job','')
        if not isinstance(id_,str) or not re.fullmatch('[0-9a-f]{32}',id_):return None
        if not isinstance(job,str) or not re.fullmatch(r'(?:guided|baseline|face-\d+)',job):return None
        generated=(folder/id_/'plan'/'generated').resolve()
        if not generated.is_relative_to(folder):return None
        files=[f for f in generated.glob(job+'--*/prompt-id.txt') if f.is_file() and f.resolve().is_relative_to(generated)]
        if len(files)!=1:return None
        ticket=files[0].read_text('utf8').strip()
        if not re.fullmatch('[A-Za-z0-9_-]{1,128}',ticket):return None
        return ticket
    except (OSError,ValueError,TypeError,AttributeError):return None

def request_json(path):
    # Local GET only; never submits/cancels or changes jobs.
    conn=http.client.HTTPConnection('127.0.0.1',8188,timeout=2)
    try:
        conn.request('GET',path)
        resp=conn.getresponse()
        if resp.status!=200:raise RuntimeError(f'HTTP {resp.status}')
        value=json.loads(resp.read(8*1024*1024+1))
        if not isinstance(value,dict):raise ValueError('Unexpected server response')
        return value
    finally:conn.close()

def queue_status(ticket,read=request_json):
    if not ticket:return 'Waiting for a confirmed ComfyUI job ID…'
    try:
        queue=read('/queue')
        if not isinstance(queue.get('queue_running'),list) or not isinstance(queue.get('queue_pending'),list):
            raise ValueError('Unexpected queue response')
        for key,msg in (('queue_running','Your job is running in ComfyUI; sampler percentage unavailable.'),
                        ('queue_pending','Your job is queued in ComfyUI.')):
            if any(isinstance(item,(list,tuple)) and len(item)>1 and item[1]==ticket for item in queue[key]):
                return msg
        h=read('/history/'+quote(ticket,safe=''))
        if ticket in h:
            entry=h[ticket]
            status=entry.get('status',{}).get('status_str')
            if status=='success':return 'ComfyUI reports success; collecting the generated image…'
            if status=='error':return 'ComfyUI reports an error; waiting for Director to handle it.'
            return 'Job history received; waiting for the Director to finish.'
        return 'Job ID confirmed; waiting for status from ComfyUI.'
    except (OSError,ValueError,RuntimeError,AttributeError,TypeError,KeyError,http.client.HTTPException):
        return 'Queue status unavailable; the existing job may still be running.'
