import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
cut, text, out = sys.argv[1], sys.argv[2], sys.argv[3]
W,H=1280,720
bg=Image.new("RGB",(W,H)); d=ImageDraw.Draw(bg)
for y in range(H):
    t=y/H; d.line([(0,y),(W,y)],fill=(int(255-80*t),int(140-60*t),int(30+90*t)))
c=Image.open(cut).convert("RGBA"); c=c.resize((int(c.width*H*0.95/c.height),int(H*0.95)))
sh=Image.new("RGBA",c.size,(0,0,0,0)); sh.putalpha(c.split()[3].filter(ImageFilter.GaussianBlur(12)))
bg.paste((0,0,0),(40,40),sh.split()[3].point(lambda v:v//2)) if False else None
bg.paste(c,(W-c.width+40,H-c.height),c)
f=ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",140)
lines=text.split("|"); y=90
for ln in lines:
    s=ln.strip()
    w=d.textlength(s,font=f,direction="rtl",language="ar"); x=40
    for dx,dy in [(-6,-6),(6,6),(-6,6),(6,-6),(0,8),(0,-8),(8,0),(-8,0)]: d.text((x+dx,y+dy),s,font=f,fill=(0,0,0),direction="rtl",language="ar")
    d.text((x,y),s,font=f,fill=(255,235,59),direction="rtl",language="ar"); y+=190
bg.save(out,quality=90)
