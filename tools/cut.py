import sys
from rembg import remove, new_session
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB"); im.thumbnail((1024,1024))
remove(im, session=new_session("u2net")).save(sys.argv[2])
