import re
from layout_text import layout_block, terminal_from_source, PUNCT_MAP, atoms_from_text, escape_atom

CTRL_CODES = {
 '<PAGE>':0x49,'<PKMN>':0x4a,'<_CONT>':0x4b,'<SCROLL>':0x4c,'<NEXT>':0x4e,'<CNPAGE>':0x4d,'<LINE>':0x4f,
 '<PARA>':0x51,'<PLAYER>':0x52,'<RIVAL>':0x53,'<POKE>':0x54,'<CONT>':0x55,'<……>':0x56,
 '<DONE>':0x57,'<PROMPT>':0x58,'<TARGET>':0x59,'<USER>':0x5a,'<PC>':0x5b,'<TM>':0x5c,
 '<TRAINER>':0x5d,'<ROCKET>':0x5e,'<DEXEND>':0x5f,'<PK>':0xe1,'<MN>':0xe2,'<LV>':0x6e,
 '<ID>':0x73,'<to>':0x70,'<COLON>':0x6d,
 '<NEXT1>':0x48,
}
TOKEN_RE=re.compile(r'<[^>]+>|\{TX:[^}]*\}')

def normalize_punct_text(s):
    # replace fullwidth punctuation with ASCII only where ASCII charmap supports it
    for a,b in PUNCT_MAP.items(): s=s.replace(a,b)
    s=s.replace('　',' ')
    return s

def encode_text(gs, s, normalize_punct=True):
    if normalize_punct: s=normalize_punct_text(s)
    out=bytearray(); pos=0
    for m in TOKEN_RE.finditer(s):
        for ch in s[pos:m.start()]:
            out += gs.encode_char(ch)
        tok=m.group(0)
        if tok.startswith('{TX:'):
            out += bytes(int(x,16) for x in tok[4:-1].split())
        elif tok in CTRL_CODES:
            out.append(CTRL_CODES[tok])
        else:
            # unknown token: try treat as text
            for ch in tok: out += gs.encode_char(ch)
        pos=m.end()
    for ch in s[pos:]:
        out += gs.encode_char(ch)
    return bytes(out)

COMPACT_BREAKS={'<NEXT>','<LINE>','<BR>','<PARA>','<PAGE>','<CONT>','<_CONT>','<SCROLL>'}

def encode_compact_text(gs, s):
    """Encode menu/name-table text using compact 8x8 Chinese glyphs.
    Newlines become the compact newline control code $1E (obeys hUILayoutFlags)."""
    s=normalize_punct_text(s.replace('\r','').replace('\n',' '))
    out=bytearray(); pos=0
    for m in TOKEN_RE.finditer(s):
        for ch in s[pos:m.start()]:
            out += gs.encode_compact_char(ch)
        tok=m.group(0)
        if tok.startswith('{TX:'):
            out += bytes(int(x,16) for x in tok[4:-1].split())
        elif tok in ('<NEXT>','<LINE>','<BR>','<NEXT1>'):
            out.append(0x4E)
        elif tok in ('<PARA>','<PAGE>','<CONT>','<_CONT>','<SCROLL>'):
            out.append(0x4D)
        elif tok in CTRL_CODES:
            out.append(CTRL_CODES[tok])
        else:
            for ch in tok: out += gs.encode_compact_char(ch)
        pos=m.end()
    for ch in s[pos:]:
        out += gs.encode_compact_char(ch)
    return bytes(out)

def encode_compact_ui(gs, trans, src_bytes):
    """Encode a UI string while keeping the original positions of every
    <NEXT>-separated line. Menus index into these strings by fixed offsets."""
    body = src_bytes[:-1] if src_bytes and src_bytes[-1] == 0x50 else src_bytes
    line_lens=[]; cur=0
    for b in body:
        if b in (0x4E,0x1F,0x1E):
            line_lens.append(cur); cur=0
        else:
            cur+=1
    line_lens.append(cur)
    # split translation on newline markers
    tr=trans.replace('\r','').replace('\n','<NEXT>')
    parts=re.split(r'<NEXT>|<LINE>|<BR>', tr)
    if len(parts)!=len(line_lens):
        raise ValueError(f'UI line count mismatch: src={len(line_lens)} trans={len(parts)} {tr!r}')
    out=bytearray()
    for i,(part,ln) in enumerate(zip(parts,line_lens)):
        enc=encode_compact_text(gs, part)
        if len(enc)>ln:
            raise ValueError(f'UI line too long: {part!r} enc={len(enc)} slot_line={ln}')
        out+=enc
        out+=b'\x7f'*(ln-len(enc))
        if i<len(parts)-1:
            out.append(0x4E)
    return bytes(out)+b'\x50'

def prepare_translation(src_text, trans_text, kind='nondex'):
    """Return (laid_out_token_text, terminal_suffix, pages)."""
    tr=trans_text.replace('\r','').replace('\n',' ')
    terminal=''
    if kind=='dex':
        # preserve DEXEND; allow PAGE paragraphs from source/translation
        terminal='<DEXEND>'
        tr=tr.replace('<DEXEND>','')
    else:
        src_term=terminal_from_source(src_text)
        # source terminal tokens (DONE/PROMPT/DEXEND) and trailing TX
        m=None
        for t in ('<DONE>','<PROMPT>','<DEXEND>'):
            i=src_text.rfind(t)
            if i>=0 and (m is None or i>m[0]): m=(i,t)
        if m:
            terminal=src_text[m[0]:].replace('<END>','')
            tr=re.sub(r'(<DONE>|<PROMPT>|<DEXEND>)(?:\{TX:[^}]*\})*\s*$','',tr)
        else:
            # line/page break hints at end of fragment
            st=src_text.rstrip()
            if st.endswith('<LINE>') or st.endswith('<NEXT>'):
                terminal='<NEXT>'
            elif st.endswith('<CONT>') or st.endswith('<_CONT>') or st.endswith('<SCROLL>'):
                terminal='<CNPAGE>'
        tr=re.sub(r'<DONE>|<PROMPT>|<DEXEND>','',tr)
    prompt_reserve = terminal.startswith('<PROMPT>')
    # if translation contains explicit <PARA>/<PAGE>, layout_block handles as paragraphs
    laid,pages=layout_block(tr, terminal=terminal, prompt_reserve=prompt_reserve)
    if kind=='dex':
        # The Pokédex/starter-preview screen uses the original <PAGE> control
        # code for page waits.  Our general textbox layout uses <CNPAGE>.
        laid=laid.replace('<CNPAGE>','<PAGE>')
    return laid, terminal, pages
