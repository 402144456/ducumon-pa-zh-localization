import gzip, re, subprocess, sys
from pathlib import Path
from PIL import Image
from fusion8 import fusion8_glyph
from layout_text import PUNCT_MAP

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
TOOLS = ROOT / 'tools'
RGB = TOOLS / 'rgbds'
UNIFONT = TOOLS / 'unifont.hex'
FONT_PNG = TOOLS / 'pokered_src' / 'pokered-master' / 'gfx' / 'font' / 'font.png'

def assemble(src, name, extra_sections_ok=True):
    o = ROOT / (name + '.o'); gb = ROOT / (name + '.gb'); sym = ROOT / (name + '.sym'); mapf = ROOT / (name + '.map')
    r = subprocess.run([str(RGB/'rgbasm.exe'), '-o', str(o), str(src)], capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode: raise RuntimeError('rgbasm failed:\n'+r.stdout+r.stderr)
    r = subprocess.run([str(RGB/'rgblink.exe'), '-m', str(mapf), '-n', str(sym), '-o', str(gb), str(o)], capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode: raise RuntimeError('rgblink failed:\n'+r.stdout+r.stderr)
    syms = {}
    for line in sym.read_text(encoding='utf-8').splitlines():
        if line.startswith(';') or ' ' not in line: continue
        a, n = line.split(' ', 1)
        if ':' in a:
            bank, addr = a.split(':'); syms[n] = (int(bank, 16), int(addr, 16))
    return gb.read_bytes(), syms

def apply_engine(rom):
    rom = bytearray(rom)
    eng, syms = assemble(SCRIPT_DIR/'cn_engine.asm', 'cn_engine')
    def get(data, syms, name): return data[syms[name][0]*0x4000 + (syms[name][1]-0x4000):]
    # ROM0 hook bytes from 0x3ED1 to the end of ROM0
    hook = eng[0x3ED1:0x4000]
    rom[0x3ED1:0x3ED1+len(hook)] = hook
    # Small ROM0 code caves: new-text-block row shift and <LINE> handling.
    for addr, length in ((0x0028, 0x07), (0x002F, 0x11), (0x0068, 0x08), (0x0070, 0x0D), (0x0080, 0x20), (0x00A0, 0x1D), (0x11C8, 0x08), (0x11D0, 0x0F)):
        if any(rom[addr:addr+length]):
            raise ValueError(f'ROM0 cave at {addr:#06x} is not empty')
        rom[addr:addr+length] = eng[addr:addr+length]
    # bank 3D engine section starts at CPU $4000.
    off = 0x3D * 0x4000
    # section runs until end of file content; copy up to 0x1000 bytes for safety (zero-padded in linked file)
    rom[off:off+0x1000] = eng[off:off+0x1000]
    # hook PlaceNextChar
    rom[0x187B:0x187E] = bytes([0xC3, 0xD1, 0x3E])
    # hook default char write
    a_ascii = syms['CN_ASCII_TRAMP'][1]
    rom[0x190D:0x1911] = bytes([0xC3, a_ascii & 0xFF, a_ascii >> 8, 0x00])
    # Wrap the Pokedex description print: repair the already-drawn Info panel
    # before $1A69 prints the description.
    if rom[0x40427:0x4042A] != bytes([0xCD, 0x69, 0x1A]):
        raise ValueError('unexpected Pokedex description call bytes')
    rom[0x40427:0x4042A] = bytes([0xCD, 0xA6, 0x00])
    # Text scrolling shifts wTileMap rows 14-16 up one row.  Shift the glyph
    # markers with the tilemap so their bank-1 attributes stay attached.
    if rom[0x1A41:0x1A44] != bytes([0x21, 0xB8, 0xC4]):
        raise ValueError('ScrollTextUpOneLine pattern mismatch')
    scroll_hook = syms['CN_SCROLL_HOOK_ROM0'][1]
    rom[0x1A41:0x1A44] = bytes([0xC3, scroll_hook & 0xFF, scroll_hook >> 8])
    # original title screen tile sheet for VRAM $A0-$DF (captured from the source ROM)
    table = (ROOT/'source_title_tiles_A0_DF.bin').read_bytes()
    if len(table) != 1024:
        raise ValueError('title tile snapshot must be 1024 bytes')
    rom[0xC349A:0xC349A+len(table)] = table
    # stock font sheet for $A0-$DF (used before the prebuilt intro screens)
    stock = bytearray()
    for idx in range(0x20, 0x60):
        for row in load_ascii_glyphs()[idx]:
            stock += bytes([row, row])
    rom[0xC389A:0xC389A+len(stock)] = stock
    # restore stock font while LCD is off before title and intro screens
    restore_title = syms['CN_LCDOFF_RESTORE_TITLE'][1]
    restore_font = syms['CN_LCDOFF_RESTORE_FONT'][1]
    rom[0xECAF6 + 1:0xECAF6 + 3] = bytes([restore_title & 0xFF, restore_title >> 8])
    for call_operand_off in (0x7112E + 1, 0xECBC2 + 1):
        rom[call_operand_off:call_operand_off+2] = bytes([restore_font & 0xFF, restore_font >> 8])
    # intro pages end with plain '@' and wait manually; invalidate the glyph
    # cache before each wait so the following page reuses VRAM safely
    scroll_sym = syms['CN_SCROLL_RESET']
    scroll_src = scroll_sym[0] * 0x4000 + (scroll_sym[1] - 0x4000)
    rom[scroll_src:scroll_src+64] = eng[scroll_src:scroll_src+64]
    for call_operand_off in (0xECBEB + 1, 0xECBFA + 1, 0xECC09 + 1):
        rom[call_operand_off:call_operand_off+2] = bytes([scroll_sym[1] & 0xFF, scroll_sym[1] >> 8])
    page1 = syms['CN_PAGE1_DELAY'][1]
    rom[0xECBE8 + 1:0xECBE8 + 3] = bytes([page1 & 0xFF, page1 >> 8])
    # After the boot warning turns the LCD off, clear stale glyph markers and
    # VRAM bank bits before the title screen turns the LCD back on.
    clean = syms['CN_TITLE_TRANSITION_CLEAN']
    clean_end = syms['CN_TITLE_TRANSITION_CLEAN_END']
    if clean[0] != 0x3B or clean_end[0] != 0x3B:
        raise ValueError('title transition cleanup is not in bank 3B')
    clean_src = clean[0] * 0x4000 + (clean[1] - 0x4000)
    clean_len = clean_end[1] - clean[1]
    if clean_len <= 0:
        raise ValueError('empty title transition cleanup')
    if any(rom[clean_src:clean_src + clean_len]):
        raise ValueError('bank 3B title cleanup cave is not empty')
    rom[clean_src:clean_src + clean_len] = eng[clean_src:clean_src + clean_len]
    if rom[0xECAF9:0xECAFC] != bytes([0xCD, 0x78, 0x3E]):
        raise ValueError('unexpected title LCD-on call bytes')
    rom[0xECAFA:0xECAFC] = bytes([clean[1] & 0xFF, clean[1] >> 8])
    # The status screen's palette setup clears the bank bit on the status-value
    # glyph cell after it is drawn.  Re-apply the glyph attribute bits for that
    # row just before the original wait-for-button call.
    statusfix = syms['CN_STATUS_ATTR_FIX']
    statusfix_end = syms['CN_STATUS_ATTR_FIX_END']
    if statusfix[0] != 0x04 or statusfix_end[0] != 0x04:
        raise ValueError('status screen attr fix is not in bank 4')
    sf_src = statusfix[0] * 0x4000 + (statusfix[1] - 0x4000)
    sf_len = statusfix_end[1] - statusfix[1]
    if sf_len <= 0:
        raise ValueError('empty status screen attr fix')
    if any(rom[sf_src:sf_src + sf_len]):
        raise ValueError('bank 4 status attr fix cave is not empty')
    rom[sf_src:sf_src + sf_len] = eng[sf_src:sf_src + sf_len]
    if rom[0x101DF:0x101E2] != bytes([0xCD, 0xBF, 0x36]):
        raise ValueError('unexpected status screen wait-button call bytes')
    rom[0x101E0:0x101E2] = bytes([statusfix[1] & 0xFF, statusfix[1] >> 8])
    # Invalidate the glyph cache at the start of the status screen, before its
    # name/category/height-weight labels and sprite are drawn.
    status_cache = syms['CN_STATUS_CACHE_INVALIDATE']
    status_cache_end = syms['CN_STATUS_CACHE_INVALIDATE_END']
    if status_cache[0] != 0x04 or status_cache_end[0] != 0x04:
        raise ValueError('status cache hook is not in bank 4')
    sc_src = status_cache[0] * 0x4000 + (status_cache[1] - 0x4000)
    sc_len = status_cache_end[1] - status_cache[1]
    if sc_len <= 0:
        raise ValueError('empty status cache hook')
    if any(rom[sc_src:sc_src + sc_len]):
        raise ValueError('bank 4 status cache cave is not empty')
    rom[sc_src:sc_src + sc_len] = eng[sc_src:sc_src + sc_len]
    if rom[0x100A8:0x100AB] != bytes([0xCD, 0xAE, 0x22]):
        raise ValueError('unexpected status screen update-sprites call bytes')
    rom[0x100A9:0x100AB] = bytes([status_cache[1] & 0xFF, status_cache[1] >> 8])
    # The second summary page's PP labels (tile $72) can keep a stale bank bit;
    # clear it on the four PP-label rows without touching dynamic glyph cells.
    status2 = syms['CN_STATUS2_ATTR_FIX']
    status2_end = syms['CN_STATUS2_ATTR_FIX_END']
    if status2[0] != 0x04 or status2_end[0] != 0x04:
        raise ValueError('status2 attr fix is not in bank 4')
    s2_src = status2[0] * 0x4000 + (status2[1] - 0x4000)
    s2_len = status2_end[1] - status2[1]
    if s2_len <= 0:
        raise ValueError('empty status2 attr fix')
    if any(rom[s2_src:s2_src + s2_len]):
        raise ValueError('bank 4 status2 attr cave is not empty')
    rom[s2_src:s2_src + s2_len] = eng[s2_src:s2_src + s2_len]
    if rom[0x10413:0x10416] != bytes([0xCD, 0xBF, 0x36]):
        raise ValueError('unexpected second status screen wait call bytes')
    rom[0x10414:0x10416] = bytes([status2[1] & 0xFF, status2[1] >> 8])
    # Overlay per-cell glyph attributes into the overworld window-attribute
    # update path.  The routine lives in the unused tail of bank 2C; hook the
    # common exit of the window attribute preparation routine.
    ov = syms['CN_WIN_ATTR_OVERLAY']
    ov_src = ov[0] * 0x4000 + (ov[1] - 0x4000)
    if ov[0] != 0x2C or ov_src >= 0xB4000:
        raise ValueError('CN_WIN_ATTR_OVERLAY is not in bank 2C')
    if any(rom[ov_src:0xB4000]):
        raise ValueError('bank 2C overlay cave is not empty')
    rom[ov_src:0xB4000] = eng[ov_src:0xB4000]
    original_exit = bytes([0xF1, 0xE0, 0x70, 0xC9])  # POP AF; LDH [$70],A; RET
    if rom[0xB151F:0xB1523] != original_exit:
        raise ValueError('unexpected window attribute preparation exit bytes')
    rom[0xB151F:0xB1523] = bytes([0xC3, ov[1] & 0xFF, ov[1] >> 8, 0x00])
    return rom

# ASCII charmap from stock Pokemon Red (English section)
ASCII = {}
for i,c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ'): ASCII[c]=0x80+i
ASCII.update({'(' :0x9a, ')':0x9b, ':':0x9c, ';':0x9d, '[':0x9e, ']':0x9f})
for i,c in enumerate('abcdefghijklmnopqrstuvwxyz'): ASCII[c]=0xa0+i
ASCII.update({'é':0xba, "'":0xe0, '-':0xe3, '?':0xe6, '!':0xe7, '.':0xe8, '▷':0xec, '▶':0xed, '▼':0xee, '♂':0xef, '¥':0xf0, '×':0xf1, '/':0xf3, ',':0xf4, '♀':0xf5, ' ':0x7f})
for i in range(10): ASCII[str(i)]=0xf6+i
# multi-char token glyph codes (render as sequences of ASCII)
TOKEN_GLYPHS = {'<PKMN>':'<PK><MN>', '<PK>':'<PK>', '<MN>':'<MN>', '<POKE>':'#', '<POKémon>':'#'}
TOKEN_CODES = {
    '<PAGE>':0x49, '<PKMN>':0x4a, '<_CONT>':0x4b, '<SCROLL>':0x4c, '<NEXT>':0x4e, '<LINE>':0x4f,
    '<PARA>':0x51, '<PLAYER>':0x52, '<RIVAL>':0x53, '<POKE>':0x54, '<CONT>':0x55, '<……>':0x56,
    '<DONE>':0x57, '<PROMPT>':0x58, '<TARGET>':0x59, '<USER>':0x5a, '<PC>':0x5b, '<TM>':0x5c,
    '<TRAINER>':0x5d, '<ROCKET>':0x5e, '<DEXEND>':0x5f, '<PK>':0xe1, '<MN>':0xe2, '<LV>':0x6e,
    '<ID>':0x73, '<to>':0x70, '<COLON>':0x6d, '<BR>':0x4e,
}

def load_unifont(chars):
    out={}
    with open(UNIFONT, 'rt', encoding='ascii', errors='ignore') as f:
        for line in f:
            cp, _, hx = line.strip().partition(':')
            if len(cp)!=4: continue
            ch=chr(int(cp,16))
            if ch in chars:
                data=bytes.fromhex(hx)
                out[ch]=data
                chars.discard(ch)
                if not chars: break
    return out

def tile_order_glyph(u, ascii_glyph=False):
    # Unifont 16x16: 32 bytes, row-major, two bytes per row (left,right)
    if len(u) == 16:
        rows = [(u[r], 0) for r in range(16)]
    elif len(u) == 32:
        rows = [(u[r*2], u[r*2+1]) for r in range(16)]
    else:
        # normalize unknown bitmap lengths defensively
        u = (u + b'\0'*32)[:32]
        rows = [(u[r*2], u[r*2+1]) for r in range(16)]
    if ascii_glyph:
        # only first 8 rows, left byte
        return bytes(rows[r][0] for r in range(8))
    left_top = bytes(rows[r][0] for r in range(8))
    right_top = bytes(rows[r][1] for r in range(8))
    left_bot = bytes(rows[r][0] for r in range(8,16))
    right_bot = bytes(rows[r][1] for r in range(8,16))
    return left_top + right_top + left_bot + right_bot

def load_ascii_glyphs():
    im=Image.open(FONT_PNG).convert('L')
    glyphs=[]
    for idx in range(128):
        x=(idx%16)*8; y=(idx//16)*8
        rows=[]
        for yy in range(8):
            v=0
            for xx in range(8):
                if im.getpixel((x+xx,y+yy))<128:
                    v |= 1<<(7-xx)
            rows.append(v)
        glyphs.append(bytes(rows))
    return glyphs

# Segments: (bank, cpu_base, count)
SEGMENTS=[(0x3E,0x4000,512),(0x3F,0x4000,512),(0x38,0x629D,235),(0x34,0x4E2B,397),(0x35,0x461C,462),(0x3A,0x5FAF,256),(0x3B,0x623A,116),(0x37,0x7162,116),(0x36,0x7860,61),(0x33,0x7BDF,33),(0x32,0x7412,95),(0x30,0x7C9A,27)]
COMPACT_BASE=2048
def segment_for_id(gid):
    x=gid
    for bank,base,cap in SEGMENTS:
        if x<cap: return bank,base,x*32
        x-=cap
    raise ValueError('glyph id out of segment capacity')

def glyph_file_offset(gid):
    bank, base, off = segment_for_id(gid)
    return bank*0x4000 + (base-0x4000) + off

class GlyphStore:
    def __init__(self):
        self.chars=[]  # list of chars, index = gid-128
        self.map={}
        self.compact=[]  # compact 8x8 chars, gid = COMPACT_BASE + index
        self.compact_map={}
        self.ascii=load_ascii_glyphs()
    def add(self,ch):
        if ch in ASCII or ch in self.map: return
        if ch in TOKEN_CODES: return
        self.map[ch]=128+len(self.chars); self.chars.append(ch)
    def add_text(self,s):
        i=0
        # remove tokens first
        s2=re.sub(r'<[^>]+>|\{TX:[^}]*\}', '', s)
        for ch in s2:
            if ch==' ': continue
            self.add(ch)
    def add_compact_text(self,s):
        s=re.sub(r'<[^>]+>|\{TX:[^}]*\}', '', s)
        for a,b in PUNCT_MAP.items(): s=s.replace(a,b)
        s=s.replace('　',' ')
        for ch in s:
            if ch==' ' or ch in ASCII or ch in self.compact_map: continue
            # Compact glyph ids are emitted as <prefix>,<low byte>.  The game
            # scans several name/stat tables for the $50 string terminator, so
            # never let a real compact glyph use $50 as its low byte.
            if (len(self.compact) & 0xFF) == 0x50:
                self.compact.append(None)
            self.compact_map[ch]=COMPACT_BASE+len(self.compact); self.compact.append(ch)
    def encode_char(self,ch):
        if ch in self.map:
            page=(gid:=self.map[ch]) - 128
            page//=256
            if page<7:
                prefix=0xC1+page
            elif page==7:
                prefix=0xCF
            else:
                raise ValueError('normal glyph page overflow')
            return bytes([prefix, (gid-128)%256])
        if ch in ASCII: return bytes([ASCII[ch]])
        raise ValueError(f'no glyph for {ch!r}')
    def encode_compact_char(self,ch):
        if ch in ASCII: return bytes([ASCII[ch]])
        if ch in self.compact_map:
            idx=self.compact_map[ch]-COMPACT_BASE
            page=idx>>8
            if page>=3: raise ValueError('compact glyph page overflow')
            prefix=(0xC8,0xDD,0xEC)[page]
            return bytes([prefix, idx&0xFF])
        raise ValueError(f'no compact glyph for {ch!r}')
    def write(self,rom):
        # ASCII glyph ids 0..127, padded to 32 bytes
        for gid,g in enumerate(self.ascii):
            bank,base,off=segment_for_id(gid)
            fo=bank*0x4000+(base-0x4000)+off
            rom[fo:fo+32]=g+b'\0'*(32-len(g))
        uni=load_unifont(set(self.chars))
        for i,ch in enumerate(self.chars):
            if ch not in uni: raise ValueError('missing unifont glyph '+ch)
            g=tile_order_glyph(uni[ch], ascii_glyph=False)
            bank,base,off=segment_for_id(128+i)
            fo=bank*0x4000+(base-0x4000)+off
            rom[fo:fo+32]=g
        if 128+len(self.chars)>COMPACT_BASE:
            raise ValueError('normal glyphs overlap compact base')
        for i,ch in enumerate(self.compact):
            if ch is None:
                g=b'\0'*32
            else:
                g=fusion8_glyph(ch)
                if g is None: raise ValueError('missing fusion8 glyph '+ch)
            bank,base,off=segment_for_id(COMPACT_BASE+i)
            fo=bank*0x4000+(base-0x4000)+off
            rom[fo:fo+32]=g+b'\0'*(32-len(g))
