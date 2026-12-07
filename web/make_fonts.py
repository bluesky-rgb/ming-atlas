"""把思源宋体（Noto Serif CJK SC）裁剪成只含页面用到的字，输出 web/fonts/*.woff2。

改了旁白、出现新字时运行一次（build.py 会提示缺字）：
    python web/build.py && python web/make_fonts.py && python web/build.py
需要 fontTools，以及系统里装有 Noto Serif CJK（Debian/Ubuntu: apt install fonts-noto-cjk-extra）。
字体许可：SIL Open Font License 1.1，允许裁剪后随网页分发。
"""
import sys, subprocess, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import brotli_shim  # noqa: F401  woff2 需要 brotli
from fontTools.ttLib import TTFont, TTCollection
from fontTools import subset

HERE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/usr/share/fonts/opentype/noto')
WEIGHTS = [(500, 'NotoSerifCJK-Medium.ttc'), (700, 'NotoSerifCJK-Bold.ttc'), (900, 'NotoSerifCJK-Black.ttc')]
EXTRA = '，。、；：？！“”‘’（）《》—…·「」【】〔〕'

import re as _re
def visible_text(h):
    """去掉 CSS/JS 注释后的页面文字（注释里的字不会显示，不必放进字体）。"""
    h = _re.sub(r"(?<![\w\"'])/\*[\s\S]*?\*/", "", h)  # 不把 accept="audio/*" 这类属性当成注释开头
    return _re.sub(r"(?<![:'\"\\])//[^\n]*", "", h)
html = visible_text((HERE / 'index.html').read_text(encoding='utf-8'))
chars = {c for c in html if ord(c) > 127} | {chr(i) for i in range(32, 127)} | set(EXTRA)
(HERE / 'fonts').mkdir(exist_ok=True)
for w, name in WEIGHTS:
    col = TTCollection(SRC / name)
    idx = next(i for i, f in enumerate(col.fonts) if ' SC' in f['name'].getDebugName(1))
    opts = subset.Options(); opts.flavor = 'woff2'; opts.notdef_outline = True; opts.hinting = False; opts.desubroutinize = False  # 只保留常用排版特性，去掉字形微调
    font = TTFont(SRC / name, fontNumber=idx, lazy=False)
    sub = subset.Subsetter(opts); sub.populate(text=''.join(chars)); sub.subset(font)
    out = HERE / 'fonts' / f'ming-serif-{w}.woff2'
    subset.save_font(font, str(out), opts)
    print(f'{out.name}: {len(chars)} 字, {out.stat().st_size // 1024} KB')
