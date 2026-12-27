"""Stencil-only corrective generation for whole stencil and selected rectangles."""
import re,uuid
from PIL import Image
from . import core
from .core import read,write
from .imaging import load,digest,validate_region,blend_region
from .vision import VisionSession
from .stencil_guard import inspect_crop,changed_fraction

POLICY='stencil-only-v1'
PROMPT=('Edit the existing black ink engraving stencil in the supplied image. '
        'Return only the revised drawing, NOT a photograph or a photographic rendering. '
        'Keep the same framing, orientation, subject, proportions and existing details except '
        'for the requested artistic change. Use clean black lines, selective solid black ink '
        'and pure white negative space. No color, photographic texture, gradients, shadows '
        'from a real scene, new background, or invented details. ')

class GuardedSession(VisionSession):
    def require_policy(self,p):
        if p.get('mode')!='face' and p.get('edit_policy')!=POLICY:
            raise ValueError('Discard the old proposal and create it again under Stencil Guard. The old plan may contain a photo.')

    def create_plan(self,p,plan):
        if p['mode']=='face':
            return super().create_plan(p,plan)
        self.require_policy(p)
        plan.mkdir()
        im=load(self.current)
        if p['mode']=='region':
            im=im.crop(validate_region(p['box'],im.size))
        im.save(plan/'current.png')
        scope=('The input is only the selected rectangle. Keep the crop boundaries and return the same framing. '
               if p['mode']=='region' else '')
        job=dict(id='baseline',source='current.png',references=[],
                 prompt=PROMPT+scope+'Artist direction: '+p['objective']+' Return black ink on white only.',
                 seed=p['seed'],asset_sha256={'current.png':digest(plan/'current.png')})
        write(plan/'jobs.json',dict(schema_version=1,mode=POLICY,jobs=[job]))
        return job['id']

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
            validate_region(box,load(self.current).size)
            info['box']=list(box)
        info['edit_policy']=POLICY
        self.state['pending']=info
        self.save()

    def generate(self,approved=False,resume=False,progress=lambda msg:None):
        p=self.state['pending']
        if approved is not True or not p or p['status']!=('started' if resume else 'proposed'):
            raise ValueError('A current proposal needs explicit approval.')
        if p.get('mode')=='face':
            return super().generate(approved,resume,progress)
        self.require_policy(p)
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
            args=['generate',plan,job,'--backstage',core.BACK,'--strength',p['strength']]
            if p['adapter']:args+=['--adapter',p['adapter']]
            progress('Checking the local ComfyUI graph and model…')
            core.run(*args)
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
        core.run(*args,'--submit')
        donors=list((plan/'generated').glob(job+'--*/candidate.png'))
        if len(donors)!=1:raise ValueError('Check the generated candidate folder.')
        progress('Candidate saved. Building the revision preview…')
        donor=donors[0];candidate=work/'revision.png'
        base=load(self.current)
        raw=load(donor)
        before=base.crop(tuple(p['box'])) if p['mode']=='region' else base
        report=inspect_crop(before,raw)
        report.update(raw_sha256=digest(donor),base_sha256=p['base_sha256'])
        write(work/'stencil-guard.json',report)
        p['guard_report']=(work/'stencil-guard.json').relative_to(self.folder).as_posix()
        p['raw_candidate']=donor.relative_to(self.folder).as_posix()
        if not report['passed']:
            msg='Rejected before blending. Current stencil unchanged. '+ '; '.join(report['reasons'])+'.'
            p.update(status='blocked',assessment=msg)
            p.pop('candidate',None)
            p.pop('candidate_sha256',None)
            self.save()
            return self.log('assistant',msg+' Discard and try a new instruction. Raw output saved for inspection.')
        if p['mode']=='region':
            blend_region(base,raw,p['box']).save(candidate)
        else:
            raw.resize(base.size,Image.Resampling.LANCZOS).save(candidate)
        p['guarded_revision_sha256']=digest(candidate)
        p.update(status='preview',candidate=candidate.relative_to(self.folder).as_posix())
        self.save()
        progress('Comparing revision with the current stencil…')
        msg=self.evaluate()
        self.log('assistant','A new candidate was generated. Review the preview and choose Keep or Reject. '+msg)
        return msg


    def evaluate(self):
        p=self.state.get('pending')
        if p and p['mode']!='face':
            self.require_policy(p)
            self.verify_guard(p)
        msg=super().evaluate()
        if p['mode']!='face':
            before,after=load(self.current),load(self.path(p['candidate']))
            if p['mode']=='region':
                before,after=before.crop(tuple(p['box'])),after.crop(tuple(p['box']))
            fraction=changed_fraction(before,after)
            msg+=f" Selected edit area: {fraction:.1%} of pixels changed appreciably."
            if fraction<.005:
                msg+=' Very little changed; inspect before keeping.'
            p['assessment']=msg
            self.save()
        return msg

    def verify_guard(self,p):
        if p['status']!='preview' or not p.get('guard_report') or not p.get('raw_candidate'):
            raise ValueError('No approved guarded preview. Discard and create a new proposal.')
        qa=read(self.path(p['guard_report']))
        raw=self.path(p['raw_candidate'])
        candidate=self.path(p['candidate'])
        if (qa.get('passed') is not True or qa.get('base_sha256')!=p['base_sha256']
                or qa.get('raw_sha256')!=digest(raw)
                or p.get('guarded_revision_sha256')!=digest(candidate)):
            raise ValueError('Guard evidence or revision changed; discard and create a new proposal.')

    def decide(self,accept):
        p=self.state.get('pending')
        if accept and p and p['mode']!='face':
            self.require_policy(p)
            self.verify_guard(p)
        return super().decide(accept)
