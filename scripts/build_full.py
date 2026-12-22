import json,re,sys
from pathlib import Path
SCRIPT_DIR=Path(__file__).resolve().parent
ROOT=SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
from zh_engine_lib import apply_engine, GlyphStore, segment_for_id, SEGMENTS, COMPACT_BASE
from text_encode import prepare_translation, encode_text, encode_compact_text, encode_compact_ui
from fusion8 import fusion8_glyph
def load(p): return json.load(open(ROOT/p,encoding='utf-8'))
def no_scroll(s):
    # The original <CONT>/<SCROLL> handlers scroll the 8px text buffer upward.
    # Our 16px Chinese glyph lines occupy two tile rows, so scrolling splits
    # the line bitmaps.  Use the game's native paragraph/page mechanism instead.
    return s.replace('<CONT>','<PARA>').replace('<_CONT>','<PARA>').replace('<SCROLL>','<PARA>')

rom=bytearray((ROOT/'source.gbc').read_bytes())
rom=apply_engine(rom)
gs=GlyphStore()

def engine_syms():
    d={}
    for ln in open(ROOT/'cn_engine.sym',encoding='utf-8'):
        m=re.match(r'([0-9A-Fa-f]+):([0-9A-Fa-f]+)\s+(\S+)',ln)
        if m: d[m.group(3)]=(int(m.group(1),16),int(m.group(2),16))
    return d
syms=engine_syms()
def engine_segments():
    bank,addr=syms['GlyphSegments']; off=bank*0x4000+(addr-0x4000); segs=[]
    while rom[off]!=0xFF:
        bnk=rom[off]; base=rom[off+1]|(rom[off+2]<<8); cnt=rom[off+3]|(rom[off+4]<<8)
        segs.append((bnk,base,cnt)); off+=5
    return segs
if engine_segments()!=SEGMENTS:
    print('WARNING: engine GlyphSegments != Python SEGMENTS')
    print(' engine',engine_segments())
    print(' python',SEGMENTS)

# ---------- load data ----------
nondex=load('nondex.json'); tr_nd=load('tr/nondex.json')
dex=load('dex.json'); tr_dex=load('tr/dex.json')
blocks2=load('blocks2_src.json'); tr_b2=load('tr/blocks2.json') if (ROOT/'tr/blocks2.json').exists() else {}
blocks3=load('blocks3_src.json') if (ROOT/'blocks3_src.json').exists() else []
tr_b3=load('tr/blocks3.json') if (ROOT/'tr/blocks3.json').exists() else {}
blocks4=load('blocks4_src.json') if (ROOT/'blocks4_src.json').exists() else []
tr_b4=load('tr/blocks4.json') if (ROOT/'tr/blocks4.json').exists() else {}
ui=load('ui_specs.json'); tr_ui=load('tr/ui.json')
name_tables=load('name_tables.json')
tr_names={k:load(f'tr/{k}.json') for k in name_tables}
dex_cats=load('dex_categories_en.json')
tr_dexcat=load('tr/dex_categories.json')
# fix item placeholder name
for x in name_tables['items']:
    if x['en']=='?????': tr_names['items'][x['k']]='?????'

# manual fit overrides for short blocks that cannot hold a longer Chinese encoding
fit_over={
 12:'找到!',26:'<PLAYER>获得<NEXT>',30:'为什么?',32:'<PLAYER>获得<NEXT>',33:'<PLAYER>得到<NEXT>',
 35:'梦幻',36:'拉帝!',41:'Q{TX:02 80 02 80}{TX:02 80 02 80}{TX:02 80 00 d4}',
 50:'为<PLAYER>的<NEXT>',54:'换<PLAYER>的<NEXT>',73:'关都地图.',77:'<PLAYER>得¥',
 82:'<USER>的',86:'命中',91:'野生',94:'抓住!',98:'野生',99:'野生',
 125:'这么快回来?<NEXT>你的 ',130:'<PLAYER>获得<NEXT>学习器39!',132:'<PLAYER>获得<NEXT>学习器02!',
 137:'<PLAYER>获得<NEXT>',140:'!<NEXT>你还没有',143:'!<NEXT>哦!那是',146:'选个盒子.',
 150:'<USER>的',152:'<USER>的',153:'<TARGET>的',155:'<TARGET>的',158:'<TARGET>的',
 168:' <POKE>图鉴<NEXT>',172:'<PLAYER>获得<NEXT>学习器27!',174:'<PLAYER>获得<NEXT>学习器36!',
 177:'<PLAYER>获得<NEXT>学习器11!',200:'<PLAYER>获得<NEXT>学习器49!',230:'<PLAYER>获得<NEXT>学习器46!',
 241:'1, 2还有…',247:'<PLAYER>得到<NEXT>',251:'<PLAYER>获得<NEXT>学习器42!',252:'<PLAYER>找回<NEXT>学习器28!',
 262:'的',270:'<PLAYER>用了',282:'这不是从前的',291:'?我的',303:'这棵树能用居合斩砍断!',
}

# ---------- build text payloads ----------
payloads=[]  # (off, end, bytes, desc)
for x in nondex:
    k=str(x['id'])
    if k not in tr_nd: continue
    t=tr_nd[k]
    # Some text blocks are only one fragment of a larger message.  The next
    # byte after the fragment is a text command (e.g. text_ram/text_decimal)
    # that appends a name or number at the current cursor position.  Do not
    # turn such fragments into standalone messages: keep their original
    # continuation tokens, fill unused bytes with the engine's $1e no-op,
    # and put a single @ at the very end of the fragment so the following
    # command byte is reached.
    nextb=rom[x['end']] if x['end']<len(rom) else 0x50
    terminal_src=re.search(r'<DONE>|<PROMPT>|<DEXEND>',x['text']) is not None
    partial=(not terminal_src and x['end']>x['off'] and rom[x['end']-1]==0x50
             and nextb in (0x01,0x02,0x09))
    if partial:
        laid=fit_over.get(x['id'],t)
        # Keep the normal glyph pool within its 1920-glyph budget: these
        # full-width punctuation marks are not part of the normal-text set
        # used by the rest of the translation.
        laid=laid.replace('，',',').replace('：',':').replace('？','?')
        laid=no_scroll(laid)
        gs.add_text(laid)
        content=encode_text(gs,laid)
        cap=x['end']-x['off']
        if len(content)+1>cap:
            print('STILL OVER partial nondex',k,hex(x['off']),len(content)+1,cap,repr(laid[:80])); continue
        enc=content+b'\x1e'*(cap-len(content)-1)+b'\x50'
        payloads.append((x['off'],x['end'],enc,f'nondex-part:{k}'))
        continue
    if x['id'] in fit_over:
        laid=fit_over[x['id']]
    else:
        laid,term,pages=prepare_translation(x['text'],t,'nondex')
    laid=no_scroll(laid)
    gs.add_text(laid)
    enc=encode_text(gs,laid)+b'\x50'
    cap=x['end']-x['off']
    if len(enc)>cap:
        print('STILL OVER nondex',k,hex(x['off']),len(enc),cap,laid[:80]); continue
    payloads.append((x['off'],x['end'],enc,f'nondex:{k}'))
for x in dex:
    k=str(x['id']); t=tr_dex[k]
    laid,term,pages=prepare_translation(x['text'],t,'dex')
    laid=no_scroll(laid)
    gs.add_text(laid)
    enc=encode_text(gs,laid)+b'\x50'
    cap=x['end']-x['off']
    if len(enc)>cap:
        print('STILL OVER dex',k,hex(x['off']),len(enc),cap); continue
    payloads.append((x['off'],x['end'],enc,f'dex:{k}'))
# newly discovered DONE/DEXEND-terminated dialogue blocks
new2_over=[]
for x in blocks2:
    k=str(x['id'])
    if x['off']==0x71644: continue
    if k not in tr_b2: continue
    t=tr_b2[k].replace(' ','')
    laid,term,pages=prepare_translation(x['text'],t,'nondex')
    laid=no_scroll(laid)
    gs.add_text(laid)
    src_last=rom[x['end']-1]
    enc=encode_text(gs,laid)
    if src_last==0x50:
        enc += b'\x50'
    cap=x['end']-x['off']
    if len(enc)>cap:
        new2_over.append((x['id'],x['off'],len(enc),cap,laid))
        continue
    payloads.append((x['off'],x['end'],enc,f'blocks2:{k}'))
# prompt-terminated dialogue segments (e.g. Oak's speech)
new3_over=[]
for x in blocks3:
    k=str(x['id'])
    if k not in tr_b3: continue
    t=tr_b3[k].replace(' ','')
    laid,term,pages=prepare_translation(x['text'],t,'nondex')
    laid=no_scroll(laid)
    gs.add_text(laid)
    cap=x['end']-x['off']
    if term and laid.endswith(term):
        content=laid[:-len(term)]
    else:
        content=laid
        print('NO TERMINAL',k,hex(x['off']),repr(term),repr(laid[-30:]))
    enc_content=encode_text(gs,content)
    term_bytes=encode_text(gs,term) if term else b''
    pad=cap-len(enc_content)-len(term_bytes)
    if pad<0:
        new3_over.append((x['id'],x['off'],len(enc_content)+len(term_bytes),cap,laid))
        continue
    enc=enc_content+b'\x1E'*pad+term_bytes
    payloads.append((x['off'],x['end'],enc,f'blocks3:{k}'))
print('prompt-block overflows',len(new3_over))
for oid,off,elen,cap,laid in new3_over[:80]:
    print('P3OVER',oid,hex(off),elen,cap,repr(laid[:100]))
# prompt-terminated fragments followed by TX commands
new4_over=[]
for x in blocks4:
    k=str(x['id'])
    if k not in tr_b4: continue
    t=tr_b4[k].replace(' ','')
    laid,term,pages=prepare_translation(x['text'],t,'nondex')
    laid=no_scroll(laid)
    gs.add_text(laid)
    cap=x['end']-x['off']
    if term and laid.endswith(term):
        content=laid[:-len(term)]
    else:
        content=laid
        print('NO TERMINAL b4',k,hex(x['off']),repr(term),repr(laid[-30:]))
    enc_content=encode_text(gs,content)
    term_bytes=encode_text(gs,term) if term else b''
    pad=cap-len(enc_content)-len(term_bytes)
    if pad<0:
        new4_over.append((x['id'],x['off'],len(enc_content)+len(term_bytes),cap,laid))
        continue
    enc=enc_content+b'\x1E'*pad+term_bytes
    payloads.append((x['off'],x['end'],enc,f'blocks4:{k}'))
print('blocks4 overflows',len(new4_over))
for b4 in new4_over[:80]:
    print('P4OVER',b4[0],hex(b4[1]),b4[2],b4[3],repr(b4[4][:100]))
# UI
for x in ui:
    k=x['k']; t=tr_ui[k]
    gs.add_compact_text(t)
    try:
        enc=encode_compact_ui(gs,t,bytes(rom[x['off']:x['off']+x['slot']]))
    except Exception as e:
        print('UI ENCODE FAIL',k,hex(x['off']),e); continue
    cap=x['slot']
    if len(enc)>cap:
        print('STILL OVER ui',k,hex(x['off']),len(enc),cap,t); continue
    payloads.append((x['off'],x['off']+cap,enc,f'ui:{k}'))
# Names
for kind,arr in name_tables.items():
    tr=tr_names[kind]
    for x in arr:
        zh=tr.get(x['k'],'')
        gs.add_compact_text(zh)
        content=encode_compact_text(gs,zh)
        cap=x['slot']
        if len(content)+1>cap:
            print('STILL OVER name',kind,x['k'],x['en'],zh,len(content)+1,cap); continue
        if kind=='species':
            # Monster names use fixed-size records; the original table pads
            # unused bytes of each record with @ and GetMonName indexes by
            # record size rather than counting terminators.
            enc=content+b'\x50'
        else:
            # Move/item/type/class/map names are variable-length @-delimited
            # records scanned sequentially by GetName.  Extra @ bytes would
            # create phantom entries and shift every later lookup, so keep
            # exactly one terminator at the end of the original slot and fill
            # the unused bytes with spaces.
            enc=content+b'\x7f'*(cap-len(content)-1)+b'\x50'
        payloads.append((x['off'],x['off']+cap,enc,f'{kind}:{x["k"]}'))
# Battle move-info labels (direct @-terminated strings, one per original slot).
for off,cap,zh in [
    (0x3D63C, 10, '无法使用'),
    (0x3D646,  7, '变化'),
    (0x3D64D,  9, '物理'),
    (0x3D656,  8, '特殊'),
]:
    gs.add_compact_text(zh)
    content=encode_compact_text(gs,zh)
    if len(content)+1>cap:
        print('STILL OVER battle label',hex(off),zh,len(content)+1,cap); continue
    enc=content+b'\x7f'*(cap-len(content)-1)+b'\x50'
    payloads.append((off,off+cap,enc,'battlelabel:'+zh))
# Boot warning screen (plain string rendered through PlaceString)
warn_text='警告！<NEXT>VBA会白屏。<NEXT>手机正常。电脑请用<NEXT>Gambatte、BGB<NEXT>或VBA-M。<NEXT>按A继续'
gs.add_text(warn_text)
warn_enc=encode_text(gs,warn_text)+b'\x50'
if len(warn_enc)<=0xECB93-0xECB03:
    payloads.append((0xECB03,0xECB93,warn_enc,'warning'))
else:
    print('STILL OVER warning',len(warn_enc))
# Special Ducumon intro screens, printed via PlaceString at $C3CA/$C3CA/$C41A.
# Each screen uses its own four-line vertical rhythm (rows 2,4,6,8).
special_screens=[
    (0xED184,0xED1BB,'欢迎回来！<NEXT>你正在玩<NEXT>杜库蒙PA普通<NEXT>v1.0.2'),
    (0xED1BB,0xED1F6,'游戏和文档可在<NEXT>杜库蒙网站找到'),
    (0xED1F6,0xED20C,'玩得开心！-杜库蒙'),
]
for off,end,laid in special_screens:
    gs.add_text(laid)
    enc=encode_text(gs,laid)+b'\x50'
    cap=end-off
    if len(enc)>cap:
        print('STILL OVER special',hex(off),len(enc),cap,laid)
        continue
    payloads.append((off,end,enc,'special:'+hex(off)))

# Compact Chinese prompt shown at the bottom of the three special intro screens.
prompt_text='按A继续'
gs.add_compact_text(prompt_text)
prompt_enc=encode_compact_text(gs,prompt_text)+b'\x50'
if len(prompt_enc)>16:
    print('STILL OVER prompt',len(prompt_enc),prompt_enc.hex())
else:
    pbank,paddr=syms['CN_PROMPT_TEXT']
    poff=pbank*0x4000+(paddr-0x4000)
    rom[poff:poff+16]=prompt_enc+b'\x50'*(16-len(prompt_enc))
    # The original English bottom-row tilemap prompt is replaced at runtime.
    rom[0xED171:0xED183]=b'\x7f'*18

# "Now saving..." stock string in the save routine.
save_saving_text='正在保存……'
gs.add_text(save_saving_text)
save_saving_enc=encode_text(gs,save_saving_text)+b'\x50'
if len(save_saving_enc)<=0x7284C-0x7283E:
    payloads.append((0x7283E,0x7284C,save_saving_enc,'save_saving'))
else:
    print('STILL OVER save_saving',len(save_saving_enc))

# Status-screen type/ID/OT labels.  The game prints this whole block with one
# PlaceString call; there are no sub-string pointers into it, so the four lines
# can be redistributed as long as they still fit the 23-byte slot.
status_labels_text='属性1<NEXT>属性2<NEXT>ID<NEXT>训练家<NEXT>'
gs.add_compact_text(status_labels_text)
status_labels_enc=encode_compact_text(gs,status_labels_text)+b'\x50'
if len(status_labels_enc)<=23:
    payloads.append((0x1020D,0x1020D+23,status_labels_enc,'status_labels'))
else:
    print('STILL OVER status_labels',len(status_labels_enc))

# The forgot-move flow has an undecorated "And..." string at 0xA2AB2 that is
# followed by a <PROMPT> control.  It sits between translated blocks and was
# missed by the automatic discovery tables.
and_commit_text='接着...<PROMPT>'
gs.add_text(and_commit_text)
and_commit_content=and_commit_text[:-len('<PROMPT>')]
and_commit_enc=encode_text(gs,and_commit_content)
and_commit_term=encode_text(gs,'<PROMPT>')
and_commit_cap=0xA2ABA-0xA2AB2
and_commit_pad=and_commit_cap-len(and_commit_enc)-len(and_commit_term)
if and_commit_pad<0:
    print('STILL OVER manual and_commit',len(and_commit_enc)+len(and_commit_term),and_commit_cap)
else:
    payloads.append((0xA2AB2,0xA2ABA,
                     and_commit_enc+b'\x1E'*and_commit_pad+and_commit_term,
                     'manual:and_commit'))

# Pokedex category strings are inline at the head of each entry record.
# Keep each record's original byte length so the height/weight fields and the
# description pointer that follow it stay at their fixed offsets.
dex_hw_label_h='身高'
dex_hw_label_w='体重'
dex_hw_unit='磅'
for e in dex_cats:
    en=e['en']; zh=tr_dexcat.get(en)
    if zh is None:
        raise SystemExit(f'missing dex category translation: {en!r}')
    gs.add_compact_text(zh)
    content=encode_compact_text(gs,zh)
    cap=e['slot']
    if len(content)+1>cap:
        print('STILL OVER dex category',e['i'],repr(en),zh,len(content)+1,cap); continue
    enc=content+b'\x7f'*(cap-len(content)-1)+b'\x50'
    payloads.append((e['off'],e['off']+cap,enc,f'dexcat:{e["i"]}:{en}'))

# Pokedex height/weight labels and unit.  The original template uses '?'
# placeholders that PrintNumber overwrites at fixed coordinates; replace the
# two labels with compact Chinese, keep the unit at column 17, and leave the
# numeric cells to the game's own fixed-coordinate printing routine.
gs.add_compact_text(dex_hw_label_h+dex_hw_label_w+dex_hw_unit)
dex_hw=(encode_compact_text(gs,dex_hw_label_h)+b'\x4E'
        +encode_compact_text(gs,dex_hw_label_w)+b'\x7f'*6
        +encode_compact_text(gs,dex_hw_unit)+b'\x50')
dex_hw_cap=0x40469-0x40452
if len(dex_hw)>dex_hw_cap:
    print('STILL OVER dex hw template',len(dex_hw),dex_hw_cap)
else:
    payloads.append((0x40452,0x40469,
                     dex_hw+b'\x50'*(dex_hw_cap-len(dex_hw)),
                     'dex_hw_template'))

# Title-screen tagline.  The title loads a 10-glyph, 8x8 1bpp font sheet
# from bank 1A:$402F into BG tiles $60-$69.  Those glyphs are only used by
# the title tagline, so reuse five slots for our Chinese version and rewrite
# the tagline tile sequence (and starting column).
title_tag='一起来干吧'
title_tag_tiles=[0x60,0x61,0x62,0x63,0x64]
if len(title_tag)!=len(title_tag_tiles):
    raise SystemExit('title tag text/tile count mismatch')
title_font_base=0x1A*0x4000+0x2F
for ch,tile in zip(title_tag,title_tag_tiles):
    if not (0x60<=tile<=0x69):
        raise SystemExit(f'title tag tile outside 10-glyph sheet: {tile:#x}')
    g=fusion8_glyph(ch)
    if g is None or len(g)<8:
        raise SystemExit(f'missing 8x8 glyph for title tag: {ch!r}')
    off=title_font_base+(tile-0x60)*8
    payloads.append((off,off+8,g[:8],f'titleglyph:{ch}'))
if rom[0x4404:0x4407] != bytes([0x21,0x47,0xC4]):
    raise SystemExit('unexpected title tagline destination')
payloads.append((0x4405,0x4407,bytes([0x48,0xC4]),'title_tag_col'))
title_tag_data=bytes(title_tag_tiles)+b'\x50'
title_tag_cap=0x4417-0x440D
if len(title_tag_data)>title_tag_cap:
    raise SystemExit('title tagline data too long')
payloads.append((0x440D,0x4417,
                 title_tag_data+b'\x50'*(title_tag_cap-len(title_tag_data)),
                 'title_tag'))

# Battle command menu: move the right-column cursor from x=15 to x=12 so that
# it sits in the gap between 战斗/精灵 and 背包/逃跑.  The labels themselves are
# separated by the one-tile skip in CN_CGLYPH.
if rom[0x3CFF7:0x3CFFA] != bytes([0xEA,0xC7,0xC4]):
    raise SystemExit('unexpected battle menu cursor clear #1')
if rom[0x3CFFA:0x3CFFD] != bytes([0xEA,0xEF,0xC4]):
    raise SystemExit('unexpected battle menu cursor clear #2')
if rom[0x3D03C:0x3D03E] != bytes([0x06,0x0F]):
    raise SystemExit('unexpected battle menu cursor X')
payloads.append((0x3CFF8,0x3CFFA,bytes([0xC4,0xC4]),'battle_cursor_clear_top'))
payloads.append((0x3CFFB,0x3CFFD,bytes([0xEC,0xC4]),'battle_cursor_clear_bottom'))
payloads.append((0x3D03D,0x3D03E,bytes([0x0C]),'battle_cursor_right_x'))

# Battle stat names (StatModTextStrings) and vitamin stat names
# (VitaminStats).  Both tables are @-delimited and scanned with the terminator,
# so use compact glyphs (after the $50-reservation in GlyphStore) and keep
# exactly one terminator per entry.  The unused tail is filled with spaces,
# which cannot be mistaken for additional table entries.
def compact_stat_table(strings):
    for s in strings:
        gs.add_compact_text(s)
    return b''.join(encode_compact_text(gs,s)+b'\x50' for s in strings)

battle_stat_names=['攻击','防御','速度','特攻','命中率','闪避率']
battle_stat_tbl=compact_stat_table(battle_stat_names)
battle_stat_cap=0x3F8FD-0x3F8CF
if len(battle_stat_tbl)>battle_stat_cap:
    raise SystemExit(f'battle stat names too long: {len(battle_stat_tbl)}>{battle_stat_cap}')
payloads.append((0x3F8CF,0x3F8FD,
                 battle_stat_tbl+b'\x7f'*(battle_stat_cap-len(battle_stat_tbl)),
                 'battle_stat_names'))

# Pokedex labels and Info/Cry/Area/Quit menu.  The old strings occupied a
# shared 42-byte block; repack it and update the three pointers that do not
# stay at the old starts.
for s in ('见','有','战斗图鉴','信息','叫声','分布','退出'):
    gs.add_compact_text(s)
dex_label_seen=encode_compact_text(gs,'见')+b'\x50'
dex_label_own=encode_compact_text(gs,'有')+b'\x50'
dex_label_title=encode_compact_text(gs,'战斗图鉴')+b'\x50'
dex_label_menu=encode_compact_text(gs,'信息<NEXT>叫声<NEXT>分布<NEXT>退出')+b'\x50'
dex_label_blob=dex_label_seen+dex_label_own+dex_label_title+dex_label_menu
dex_label_cap=0x402CC-0x402A2
if len(dex_label_blob)>dex_label_cap:
    raise SystemExit(f'Pokedex labels too long: {len(dex_label_blob)}>{dex_label_cap}')
payloads.append((0x402A2,0x402CC,
                 dex_label_blob+b'\x7f'*(dex_label_cap-len(dex_label_blob)),
                 'dex_ui_labels'))
if rom[0x40169:0x4016B] != bytes([0xA7,0x42]):
    raise SystemExit('unexpected Pokedex Own pointer')
if rom[0x40172:0x40174] != bytes([0xAB,0x42]):
    raise SystemExit('unexpected Pokedex title pointer')
if rom[0x4017B:0x4017D] != bytes([0xB9,0x42]):
    raise SystemExit('unexpected Pokedex menu pointer')
payloads.append((0x40169,0x4016B,bytes([0xA5,0x42]),'dex_ui_own_ptr'))
payloads.append((0x40172,0x40174,bytes([0xA8,0x42]),'dex_ui_title_ptr'))
payloads.append((0x4017B,0x4017D,bytes([0xB1,0x42]),'dex_ui_menu_ptr'))

# Original Pokedex Info skips height/weight/description for species that are
# only seen (not owned).  Show the full panel for every seen species too, so
# the description box is populated and the glyph/marker repair at the
# description call runs for all entries (including Squirtle and seen-only
# Johto species).  NOP the "JP Z, waitForButtonPress" ownership branch at
# bank $10:$43C9.
if rom[0x403C9:0x403CC] != bytes.fromhex('CA2D44'):
    raise SystemExit('unexpected Pokedex ownership branch bytes')
payloads.append((0x403C9,0x403CC,b'\x00\x00\x00','pokedex_show_seen_info'))

# The Pokedex Info screen replaces the font/sprite VRAM on every visit.  Route
# its first tilemap-fill call through a tiny ROM0 stub that invalidates the
# Chinese glyph cache, so a second visit reloads its name/category/labels
# instead of reusing glyph tiles whose contents were overwritten off-screen.
if rom[0x4031A:0x4031D] != bytes.fromhex('CD7E44'):
    raise SystemExit('unexpected Pokedex tilemap-fill call bytes')
payloads.append((0x4031A,0x4031D,b'\xCD\x2F\x00','pokedex_cache_invalidate'))

# Battle send-out phrase "Go! ".  The original far string is "Go! @" at
# 0x89EFE.  The five-byte slot holds four characters plus its own
# terminator; "出发" plus @ is exactly five bytes and keeps the following
# text-end byte in place.
gs.add_compact_text('出发')
go_text=encode_compact_text(gs,'出发')+b'\x50'
if len(go_text)!=5 or go_text.count(0x50)!=1 or go_text[-1]!=0x50:
    raise SystemExit(f'unexpected encoded Go text: {go_text.hex()}')
if rom[0x89F03]!=0x50:
    raise SystemExit('unexpected Go text terminator')
payloads.append((0x89EFE,0x89F03,go_text,'battle_go_text'))

# Built-in "<TARGET>" prefix for the enemy side (ROM0 home text).
# The target's actual nickname follows immediately, so leave this English
# prefix empty instead of printing "Enemy " in battle messages.
if rom[0x199B:0x19A2] != bytes.fromhex('84ada4acb87f50'):
    raise SystemExit('unexpected EnemyText bytes')
payloads.append((0x199B,0x19A2,b'\x50'+b'\x1E'*6,'empty_enemy_prefix'))

# Report accidental overlap between payload ranges.  The build order is
# significant, so overlapping patches would silently clobber one another.
ordered=sorted(payloads,key=lambda z:z[0])
for p1,p2 in zip(ordered,ordered[1:]):
    p1_content_end=p1[0]+len(p1[2])
    if p2[0] < p1_content_end:
        print('PAYLOAD OVERLAP',hex(p1[0]),hex(p1[1]),p1[3],
              hex(p2[0]),hex(p2[1]),p2[3])

print('normal glyph chars',len(gs.chars),'compact chars',len(gs.compact),'payloads',len(payloads))
print('new-block payload overflows',len(new2_over))
for oid,off,elen,cap,laid in new2_over[:200]:
    print('NEWOVER',oid,hex(off),elen,cap,repr(laid[:60]))
# capacity check across segments
max_gid=COMPACT_BASE+len(gs.compact); cap=sum(s[2] for s in SEGMENTS)
print('glyph capacity',cap,'max glyph id',max_gid)
if max_gid>cap: raise SystemExit('too many glyphs')

# write payloads (pad leftover with 0x50)
for off,end,enc,desc in payloads:
    rom[off:off+len(enc)]=enc
    if end>off+len(enc): rom[off+len(enc):end]=b'\x50'*(end-off-len(enc))
# write glyphs
gs.write(rom)
out=ROOT/'Ducumon PA Normal v1d0d2_CHS.gbc'
out.write_bytes(rom)
print('wrote',out, len(rom))
