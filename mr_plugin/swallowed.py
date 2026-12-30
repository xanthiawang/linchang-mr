"""Finds code that a comment has swallowed: a // comment behind code that goes on with statements of its own. It happened twice in sim.js, and nothing else noticed.
Run: python3 mr_plugin/swallowed.py"""
import re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; bad = 0
CODE = re.compile(r'(?:\b(?:const|let|var|return|if|for)\b\s*\(?[^,.]{0,60}[=({].*;)|\)\s*[{;].*;|\b\w+\.\w+\([^)]*\);')
for f in [*HERE.glob('sim/*.js'), *HERE.glob('sdk/com.linchang.sdk/Runtime/*.cs')]:
    for n, line in enumerate(f.read_text(encoding='utf-8').split('\n'), 1):
        m = re.search(r'(?<![:\'"])//(?!/)(.*)$', line)
        if m and line[:m.start()].strip() and CODE.search(m[1]): bad += 1; print(f'{f.name}:{n}: {m[1].strip()[:150]}')
print('no comment has swallowed code' if not bad else f'{bad} places to look at'); sys.exit(bool(bad))
