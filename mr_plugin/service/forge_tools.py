"""Two small steps of forge.py that need PIL, numpy and trimesh. Runs in the 3D tool's own Python environment.
  forge_tools.py cut  IN.png OUT.png     removes the white background and trims, at most 512 px: the picture card shown while the model is made
  forge_tools.py view IN.png OUT.png     makes a view for a window smaller, at most 1024 px wide
  forge_tools.py lcm  IN.glb OUT.lcm     converts a model for the Unity SDK"""
import sys
from pathlib import Path

def cut(src, dst):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(src).convert('RGB'); im.thumbnail((640, 640)); w, h = im.size
    flood = im.copy(); mark = (255, 0, 254)
    for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        if min(im.getpixel((x, y))) > 225: ImageDraw.floodfill(flood, (x, y), mark, thresh=40)
    back = (np.asarray(flood) == mark).all(-1); share = back.mean()
    if not 0.05 < share < 0.98: raise SystemExit(f'background not found ({share:.0%})')
    alpha = Image.fromarray(((~back) * 255).astype('uint8')).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert('RGBA'); out.putalpha(alpha); out = out.crop(alpha.getbbox()); out.thumbnail((512, 512)); out.save(dst); print('ok', out.size)

if __name__ == '__main__':
    if sys.argv[1] == 'cut': cut(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'view':
        from PIL import Image
        im = Image.open(sys.argv[2]).convert('RGB'); im.thumbnail((1024, 1024)); im.save(sys.argv[3]); print('ok', im.size)
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'thirdparty_game/plugin'))
        from glb_to_lcm import convert
        print('ok', convert(sys.argv[2], sys.argv[3]))
