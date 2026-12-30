"""Daily Short: vertical 1080x1920 cut from long video, hook text."""
import subprocess, datetime
from zoneinfo import ZoneInfo
def make_short(src, out, hook=""):
    hook=(hook or "").replace("'","").replace(":","")[:60]
    vf=("crop=ih*9/16:ih,scale=1080:1920,"
        f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{hook}':fontsize=54:fontcolor=yellow:borderw=6:x=(w-text_w)/2:y=120")
    subprocess.run(["ffmpeg","-y","-v","error","-i",src,"-t","50","-vf",vf,
      "-c:v","libx264","-crf","19","-preset","veryfast","-c:a","aac","-b:a","160k",out],check=True)
    return out
def short_publish_at():
    et=ZoneInfo("America/New_York"); now=datetime.datetime.now(datetime.timezone.utc)
    day=(now.astimezone(et)+datetime.timedelta(days=1)).date()
    t=datetime.datetime(day.year,day.month,day.day,12,0,tzinfo=et)
    return t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
