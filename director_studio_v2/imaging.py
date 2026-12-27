"""Image preparation and measurable grayscale diagnostics (no face detection)."""
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter, ImageDraw
import hashlib, math

def load(path):
    with Image.open(path) as im:
        if im.width*im.height>24_000_000:raise ValueError("Image exceeds 24 megapixels.")
        rgb=ImageOps.exif_transpose(im).convert('RGBA')
        white=Image.new('RGBA',rgb.size,'white')
        return Image.alpha_composite(white,rgb).convert('RGB')

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
    return h.hexdigest()

def stats(im):
    hist=im.convert('L').histogram()
    n=sum(hist)
    return {'width':im.width,'height':im.height,'dark':sum(hist[:32])/n,'midtones':sum(hist[32:224])/n,
            'light':sum(hist[224:])/n}

def validate_region(box,size):
    if not isinstance(box,(tuple,list)) or len(box)!=4 or any(type(x) is not int for x in box):
        raise ValueError('Select a rectangle on the current stencil.')
    x,y,r,b=box
    if not (0<=x<r<=size[0] and 0<=y<b<=size[1] and r-x>=32 and b-y>=32):
        raise ValueError('Select a region at least 32 × 32 pixels within the stencil.')
    return tuple(box)

def crops(photo,base,box):
    x,y,r,b=validate_region(box,base.size)
    if abs((photo.width/photo.height)/(base.width/base.height)-1)>.02:
        raise ValueError('Original and stencil aspect ratios differ. Use whole-stencil correction.')
    # Artist verifies framing and decides region; normalized-coordinate crop.
    scaled=(round(x*photo.width/base.width),round(y*photo.height/base.height),
            round(r*photo.width/base.width),round(b*photo.height/base.height))
    return base.crop((x,y,r,b)),photo.crop(scaled)

def blend_region(base,donor,box):
    x,y,r,b=validate_region(box,base.size)
    w,h=r-x,b-y
    if abs((donor.width/donor.height)/(w/h)-1)>.05:
        raise ValueError('Generated crop aspect ratio differs by over 5%. Cannot safely place it.')
    patch=donor.resize((w,h),Image.Resampling.LANCZOS)
    # Feather only inside selected rectangle. Exact original pixels outside.
    edge=max(1,min(6,min(w,h)//12))
    mask=Image.new('L',(w,h))
    ImageDraw.Draw(mask).rectangle((edge,edge,w-edge-1,h-edge-1),fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(edge/2))
    merged=base.copy()
    merged.paste(patch,(x,y),mask)
    return merged

def comparison_text(before,after):
    a,b=stats(before),stats(after)
    return (f"Dark pixels {a['dark']:.1%} → {b['dark']:.1%}; midtones {a['midtones']:.1%} → {b['midtones']:.1%}. "
            f"Dimensions {a['width']}×{a['height']} → {b['width']}×{b['height']}. "
            "These are tonal diagnostics, not a likeness or quality score. Review the preview.")
