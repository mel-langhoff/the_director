"""Reject likely photographic output before any blending; never auto-convert it."""
from PIL import ImageChops, Image
from .imaging import stats

def tones(im):
    rgb=im.convert('RGB')
    r,g,b=rgb.split()
    high=ImageChops.lighter(ImageChops.lighter(r,g),b)
    low=ImageChops.darker(ImageChops.darker(r,g),b)
    h=ImageChops.subtract(high,low).histogram()
    return dict(midtones=stats(rgb)['midtones'],color=sum(h[21:])/sum(h))

def inspect_crop(before,raw):
    base,after=tones(before),tones(raw)
    limits={'midtones': min(0.30,max(.12,base['midtones']+.08)),
            'color': min(.06,max(.02,base['color']+.015))}
    reasons=[]
    for name in limits:
        if after[name]>limits[name]:
            reasons.append(f"{name.capitalize()} {after[name]:.1%} exceed {limits[name]:.1%} guard limit")
    if abs((raw.width/raw.height)/(before.width/before.height)-1)>.05:
        reasons.append('Generated image has a different aspect ratio (over 5%).')
    return dict(passed=not reasons,base=base,raw=after,limits=limits,reasons=reasons,
                method='Heuristic color, midtone and aspect guard; not a likeness or photo classifier.')

def changed_fraction(before,after):
    if before.size!=after.size:
        after=after.resize(before.size,Image.Resampling.LANCZOS)
    r,g,b=ImageChops.difference(before.convert('RGB'),after.convert('RGB')).split()
    h=ImageChops.lighter(ImageChops.lighter(r,g),b).histogram()
    return sum(h[21:])/sum(h)
