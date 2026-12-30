"""Checks the webcam path on pictures: macOS hand finder, then the gesture reader of sim/hands.js.
The pictures in local/hand_images_2026-12-28 were made by an image generator, one per gesture; they are not photographs of a person,
so this shows that the path works, not how often it is right on real hands. Run: python3 mr_plugin/hands_test/photos.py [folder]"""
import json, struct, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'local/hand_images_2026-12-28'
finder = subprocess.Popen([ROOT / 'local/bin/handpose'], stdin=subprocess.PIPE, stdout=subprocess.PIPE); rows = []
with tempfile.TemporaryDirectory() as d:
    for f in sorted(folder.glob('*.png')):
        subprocess.run(['sips', '-s', 'format', 'jpeg', '-Z', '640', f, '--out', f'{d}/x.jpg'], capture_output=True, check=True); b = Path(d, 'x.jpg').read_bytes()
        finder.stdin.write(struct.pack('<I', len(b)) + b); finder.stdin.flush(); rows.append({'file': f.stem, **json.loads(finder.stdout.readline())})
    finder.stdin.close(); Path(d, 'rows.json').write_text(json.dumps(rows))
    Path(d, 'p.mjs').write_text("import{readFileSync}from'fs';import{pose,pinching}from'%s';for(const r of JSON.parse(readFileSync('%s/rows.json')))console.log(JSON.stringify([r.file,Math.round(r.ms),r.hands.map(h=>{const j=h.joints.map(([x,y])=>[(1-x)*r.aspect,y,0]);return{side:h.side,weakest:+h.weakest.toFixed(2),pose:pose(j),pinch:pinching(j,false)}})]))" % ((HERE.parent / 'sim/hands.js').as_uri(), d))
    out = subprocess.run(['node', f'{d}/p.mjs'], capture_output=True, text=True, check=True).stdout
good = n = 0
for file, ms, hands in map(json.loads, out.splitlines()):
    if file == 'two_palms': ok = len(hands) == 2
    elif file == 'pinch': ok = any(h['pinch'] for h in hands)
    else: ok = any(h['pose'] == file and not h['pinch'] for h in hands)
    n += 1; good += ok; print('PASS' if ok else 'FAIL', f'{file:12} {ms:5} ms', hands)
print(f'{good} of {n} pictures read as intended'); sys.exit(good < n)
