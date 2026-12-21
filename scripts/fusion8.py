from fontTools.ttLib import TTFont
from PIL import Image
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FUSION8_OTB = ROOT / 'tools' / 'fusion8otb' / 'fusion-pixel-8px-monospaced-zh_hans.otb'
_font = None
_cmap = None
_subtables = None
_ebdt = None

def _load():
    global _font, _cmap, _subtables, _ebdt
    if _font is None:
        _font = TTFont(FUSION8_OTB, lazy=False)
        _cmap = _font.getBestCmap()
        _subtables = _font['EBLC'].strikes[0].indexSubTables
        _ebdt = _font['EBDT'].strikeData[0]

def fusion8_glyph(ch, top=0, reverse=False):
    _load()
    gname = _cmap.get(ord(ch))
    if not gname or gname == '.notdef':
        return None
    # find metrics
    met = None
    for ist in _subtables:
        names = getattr(ist, 'names', [])
        if gname in names:
            if hasattr(ist, 'metrics'):
                met = ist.metrics
            break
    o = _ebdt.get(gname)
    if o is None:
        return None
    o.ensureDecompiled()
    if hasattr(o, 'metrics'):
        met = o.metrics
    if met is None:
        return None
    rows = []
    for y in range(met.height):
        rb = o.getRow(y, metrics=met)
        v = rb[0] if isinstance(rb, (bytes, bytearray)) else int(rb)
        if reverse:
            v = int(f'{v:08b}'[::-1], 2)
        # OTB format 7 rows are already left-aligned in the byte
        rows.append(v & 0xFF)
    out = [0] * 8
    for y, row in enumerate(rows):
        yy = top + y
        if 0 <= yy < 8:
            out[yy] = row
    return bytes(out)

def render_sheet(chars, path, top=0, scale=8):
    W = 8 * len(chars); im = Image.new('L', (W, 8), 255); px = im.load()
    for i, ch in enumerate(chars):
        g = fusion8_glyph(ch, top=top)
        if g is None: continue
        for y in range(8):
            for x in range(8):
                if g[y] & (1 << (7 - x)): px[i * 8 + x, y] = 0
    im.resize((W * scale, 8 * scale), Image.NEAREST).save(path)

if __name__ == '__main__':
    render_sheet('选项继续新游戏男女子宝可梦背包保存',
                 Path(__file__).resolve().parent / 'font8_top0.png', top=0)
    print('saved')
