"""Daily Shorts (2): vertical 1080x1920 cuts from long video, hook text.
Short 1 = opening hook (start), 12PM ET next day.
Short 2 = mid/twist part, 7PM ET next day. Both from same long video."""
import subprocess, datetime
from zoneinfo import ZoneInfo
def make_short(src, out, hook="", start=0):
    if isinstance(hook,(list,tuple)): hook=" ".join(str(x) for x in hook)
    hook=str(hook or "").replace("'","").replace(":","")[:60]
    vf=("crop=ih*9/16:ih,scale=1080:1920,"
        f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{hook}':fontsize=54:fontcolor=yellow:borderw=6:x=(w-text_w)/2:y=120")
    subprocess.run(["ffmpeg","-y","-v","error","-ss",str(max(0,start)),"-i",src,"-t","50","-vf",vf,
      "-c:v","libx264","-crf","19","-preset","veryfast","-c:a","aac","-b:a","160k",out],check=True)
    return out
def short_publish_at(hour=12):
    et=ZoneInfo("America/New_York"); now=datetime.datetime.now(datetime.timezone.utc)
    day=(now.astimezone(et)+datetime.timedelta(days=1)).date()
    t=datetime.datetime(day.year,day.month,day.day,hour,0,tzinfo=et)
    return t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
