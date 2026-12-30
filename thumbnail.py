"""Thumbnail EXACT user viral style (locked 2026-12-31).
WHAT IF? badge top, HUGE gradient title text left, hook-line banner
below (white+cyan on black), dramatic photorealistic scene right/full,
shocked person in scene, optional label+arrow. Title-thumbnail exact
match. 1280x720. Examples: Moon Disappeared / Mega-Volcano."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
W,H=1280,720
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def _font(s):
    try: return ImageFont.truetype(FONT,s)
    except OSError: return ImageFont.load_default()
def _cover(path):
    img=Image.open(path).convert("RGB"); sc=max(W/img.width,H/img.height)
    img=img.resize((int(img.width*sc)+1,int(img.height*sc)+1))
    x=(img.width-W)//2; y=(img.height-H)//2
    return img.crop((x,y,x+W,y+H))
def _gradient_text(base, xy, text, font, top=(255,255,255), bottom=(255,140,0), stroke=10):
    # render text mask, fill vertical gradient, outline via offset draws
    tmp=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(tmp)
    d.text(xy,text,font=font,fill=(255,255,255,255),stroke_width=stroke,stroke_fill=(60,10,0,255))
    mask=Image.new("L",(W,H),0); ImageDraw.Draw(mask).text(xy,text,font=font,fill=255)
    grad=Image.new("RGB",(W,H))
    for yy in range(H):
        t=yy/H; grad.paste(tuple(int(top[i]+(bottom[i]-top[i])*t) for i in range(3)),(0,yy,W,yy+1))
    base.paste(tmp,(0,0),tmp); base.paste(grad,(0,0),mask)
    return base
def make_thumbnail(bg_image, text, out_path, person_image=None, hook_lines=None, label=None):
    img=_cover(bg_image)
    img=ImageEnhance.Color(img).enhance(1.45); img=ImageEnhance.Contrast(img).enhance(1.2); img=ImageEnhance.Sharpness(img).enhance(1.3)
    # darken left for text readability
    shade=Image.new("L",(W,H),0); sd=ImageDraw.Draw(shade)
    for x in range(W): sd.line([(x,0),(x,H)],fill=int(170*max(0,1-x/(W*0.75))))
    img=Image.composite(Image.new("RGB",(W,H),(5,8,25)),img,shade)
    d=ImageDraw.Draw(img)
    # WHAT IF? badge
    bf=_font(64); bw=d.textlength("WHAT IF?",font=bf)+44
    d.rounded_rectangle([150,28,150+bw,118],radius=14,fill=(10,10,10),outline=(255,40,40),width=6)
    d.text((172,38),"WHAT IF?",font=bf,fill=(255,214,0))
    words=(text or "WHAT IF").upper().split()
    # group into 2 lines
    lines=[" ".join(words[:2])," ".join(words[2:])] if len(words)>2 else ([" ".join(words)] if words else [])
    lines=[l for l in lines if l]
    size=150
    while size>60:
        f=_font(size)
        if all(d.textlength(l,font=f)<=W*0.58 for l in lines): break
        size-=8
    f=_font(size); y=140
    for i,l in enumerate(lines):
        img=_gradient_text(img,(36,y),l,f,top=(255,255,255) if i==0 else (255,220,0),bottom=(255,120,0),stroke=max(7,size//14))
        y+=int(size*1.05)
    d=ImageDraw.Draw(img)
    hooks=hook_lines or []
    if hooks:
        hf=_font(46)
        while hf.size>26 and max(d.textlength(h.upper(),font=hf) for h in hooks)>W*0.60: hf=_font(hf.size-3)
        bh=len(hooks)*58+22
        d.polygon([(30,y+8),(W*0.64,y-6),(W*0.62,y+bh),(28,y+bh+12)],fill=(8,8,12))
        for i,h in enumerate(hooks[:2]):
            d.text((48,y+14+i*58),h.upper(),font=hf,fill=(255,255,255) if i==0 else (0,220,255))
    if label:
        lf=_font(38); tw=d.textlength(label.upper(),font=lf)
        d.ellipse([W-330,H-210,W-70,H-90],outline=(255,160,0),width=7)
        d.text((W-200-tw/2,H-172),label.upper(),font=lf,fill=(255,214,0),stroke_width=4,stroke_fill=(0,0,0))
        d.line([(W-260,H-210),(W-330,H-300)],fill=(255,170,0),width=10)
        d.polygon([(W-330,H-330),(W-360,H-280),(W-300,H-285)],fill=(255,170,0))
    img.save(out_path,"JPEG",quality=94); print("Wrote thumbnail",out_path); return out_path
if __name__=="__main__":
    import sys; make_thumbnail(sys.argv[1],sys.argv[2],sys.argv[3])
