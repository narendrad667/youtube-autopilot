#!/usr/bin/env python3
"""What-If Moon test v2: continuous voice, scene=voice duration, bed always, silencedetect gate."""
import math, os, subprocess, wave, struct
from PIL import Image, ImageDraw, ImageFont
W,H,FPS=1920,1080,30
SCENES=[
 ("WHAT IF THE MOON","DISAPPEARED TONIGHT?","What if the Moon suddenly disappeared from Earth's sky tonight?"),
 ("FIRST HOUR","Tides begin to die","In the first hour, ocean tides would weaken, and coastal waters would fall silent."),
 ("FIRST DAY","Nights turn pitch black","Within one day, our nights would become pitch black, and nocturnal animals would lose their guide."),
 ("FIRST MONTH","Seasons start to shift","After one month, Earth's tilt would wobble, and seasons would slowly begin to shift."),
 ("FIRST YEAR","Earth is in danger","In one year, extreme seasons could threaten crops, coastlines, and life itself."),
]
# voice via kokoro-onnx if model present else synth tone placeholder (CI downloads model)
def make_voice():
    try:
        from kokoro_onnx import Kokoro
        k=Kokoro(os.environ.get("KOKORO_MODEL","kokoro-v1.0.onnx"),os.environ.get("KOKORO_VOICES","voices-v1.0.bin"))
        import soundfile as sf
        durs=[]
        for i,(_,_,txt) in enumerate(SCENES):
            s,sr=k.create(txt,voice="am_michael",speed=1.0,lang="en-us")
            sf.write(f"v{i}.wav",s,sr); durs.append(len(s)/sr)
        return durs
    except Exception as e:
        print("voice fallback",e); return [4.0]*len(SCENES)
durs=make_voice()
print("scene durations",durs,"total",sum(durs))
def font(s):
    p="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return ImageFont.truetype(p,s) if os.path.exists(p) else ImageFont.load_default()
stars=[((i*373)%W,(i*719)%H,1+i%3) for i in range(350)]
total=sum(durs)
def frame(t):
    # scene index
    acc=0; idx=0
    for i,d in enumerate(durs):
        if t<acc+d: idx=i; break
        acc+=d
    else: idx=len(durs)-1
    im=Image.new("RGB",(W,H),(5,8,25)); d=ImageDraw.Draw(im,"RGBA")
    for x,y,r in stars:
        a=120+int(100*math.sin(t*2+x)); d.ellipse([x-r,y-r,x+r,y+r],fill=(255,255,255,a))
    ex,ey,er=620,620,300
    d.ellipse([ex-er,ey-er,ex+er,ey+er],fill=(30,90,200))
    for i in range(6):
        a=t*0.08+i*1.1; cx,cy=ex+math.cos(a)*150,ey+math.sin(a)*110
        d.ellipse([cx-90,cy-45,cx+90,cy+45],fill=(40,160,90,200))
    d.ellipse([ex-er,ey-er,ex+er,ey+er],outline=(120,200,255),width=4)
    mx,my,mr=1420,320,130
    if idx==0:
        glow=int(40*abs(math.sin(t*3)))
        d.ellipse([mx-mr-glow,my-mr-glow,mx+mr+glow,my+mr+glow],fill=(255,240,180,60))
        d.ellipse([mx-mr,my-mr,mx+mr,my+mr],fill=(230,230,220))
    else:
        for a in range(0,360,12):
            x1,y1=mx+math.cos(math.radians(a))*mr,my+math.sin(math.radians(a))*mr
            x2,y2=mx+math.cos(math.radians(a+6))*mr,my+math.sin(math.radians(a+6))*mr
            d.line([x1,y1,x2,y2],fill=(255,80,80),width=5)
        d.text((mx-150,my+mr+30),"MOON VANISHED!",font=font(54),fill=(255,80,80),stroke_width=3,stroke_fill=(0,0,0))
    amp=28 if idx<2 else max(3,28-idx*7)
    pts=[(x,H-90+math.sin(x/90+t*3)*amp) for x in range(0,W,20)]
    d.polygon(pts+[(W,H),(0,H)],fill=(10,60,140,220))
    txt,sub,_=SCENES[idx]
    d.text((70,60),txt,font=font(92),fill=(255,220,0),stroke_width=5,stroke_fill=(0,0,0))
    d.text((74,170),sub,font=font(56),fill=(255,255,255),stroke_width=3,stroke_fill=(0,0,0))
    d.rectangle([0,H-12,W*t/total,H],fill=(255,60,60))
    return im
os.makedirs("frames2",exist_ok=True)
n=int(total*FPS)
for i in range(n):
 if not os.path.exists(f"frames2/{i:05d}.png"): frame(i/FPS).save(f"frames2/{i:05d}.png")
# audio: voice concat (gap 0.2s) + bed always audible
sr=44100
subprocess.run(["ffmpeg","-y","-v","error"]+sum([["-i",f"v{i}.wav"] for i in range(len(SCENES))],[])+
 ["-filter_complex","".join(f"[{i}]aresample=44100[v{i}];" for i in range(len(SCENES)))+
  "".join(f"[v{i}]" for i in range(len(SCENES)))+f"concat=n={len(SCENES)}:v=0:a=1[voice]","-map","[voice]","voice.wav"],check=True)
w=wave.open("bed2.wav","wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
vd=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0","voice.wav"]))
for i in range(int(sr*vd)):
    t=i/sr; v=0.10*math.sin(2*math.pi*110*t)+0.07*math.sin(2*math.pi*165*t)*(0.5+0.5*math.sin(2*math.pi*0.25*t))+0.05*math.sin(2*math.pi*220*t)
    w.writeframes(struct.pack("<h",int(max(-1,min(1,v))*32767)))
w.close()
subprocess.run(["ffmpeg","-y","-v","error","-framerate",str(FPS),"-i","frames2/%05d.png","-i","voice.wav","-i","bed2.wav",
 "-filter_complex","[1][2]amix=inputs=2:duration=first:weights=1 0.6,loudnorm=I=-14[a]",
 "-map","0:v","-map","[a]","-c:v","libx264","-crf","18","-preset","medium","-pix_fmt","yuv420p",
 "-c:a","aac","-b:a","192k","-shortest","test_moon2.mp4"],check=True)
# silencedetect gate
r=subprocess.run(["ffmpeg","-i","test_moon2.mp4","-af","silencedetect=noise=-35dB:d=1","-f","null","-"],capture_output=True,text=True)
print(r.stderr[r.stderr.find("silence"):][:500] or "NO SILENCE >1s PASS")
print("DONE",os.path.getsize("test_moon2.mp4"))
