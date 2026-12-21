import re
# punctuation normalization for prose (ASCII codes exist for these)
PUNCT_MAP = {'，':',','。':'.','！':'!','？':'?','：':':','；':';','（':'(','）':')'}
# tokens printed as fixed graphics / dynamic RAM text
FIXED_TOKENS = {
    '<PLAYER>': (7, 7), '<RIVAL>': (6, 6), '<PKMN>': (2, 2), '<PK>': (1, 1), '<MN>': (1, 1),
    '<POKE>': (4, 4), '<TM>': (2, 2), '<TRAINER>': (7, 7), '<TARGET>': (10, 10), '<USER>': (10, 10),
    '<PC>': (2, 2), '<ROCKET>': (6, 6), '<LV>': (2, 2), '<ID>': (2, 2), '<……>': (2, 2),
    '<PK>': (1, 1), '<MN>': (1, 1), '<COLON>': (1, 1), '<to>': (2, 2),
    '<SCROLL>': (1, 1), '<_CONT>': (1, 1), '<NEXT1>': (1, 1),
}
TERMINALS = ('<DONE>', '<PROMPT>', '<DEXEND>')
TOKEN_RE = re.compile(r'<[^>]+>|\{TX:[^}]*\}|[A-Za-z0-9]+|[^\s]')

class Atom:
    __slots__=('kind','text','width','tile','chars','is_punct')
    def __init__(self,kind,text,width,tile,chars,is_punct=False):
        self.kind=kind; self.text=text; self.width=width; self.tile=tile; self.chars=chars; self.is_punct=is_punct

def atoms_from_text(s, normalize_punct=True, drop_breaks=True, ignore_paras=True):
    """Tokenize translated text into layout atoms.
    Returns (atoms, forced_paragraphs handled as marker atoms)."""
    s=s.replace('\r','').replace('\n',' ')
    toks=[]
    pos=0
    for m in TOKEN_RE.finditer(s):
        # whitespace between tokens
        if m.start()>pos and s[pos:m.start()].strip()=='':
            # preserve whitespace run as spaces
            n=m.start()-pos
            toks.append(('space', n))
        t=m.group(0); pos=m.end()
        if t.startswith('<'):
            if t in ('<PARA>','<PAGE>'):
                if not ignore_paras: toks.append(('para',t))
            elif t in ('<NEXT>','<LINE>','<CONT>','<_CONT>','<SCROLL>','<BR>','<NEXT1>'):
                if not drop_breaks: toks.append(('para','<PARA>'))
            elif t in TERMINALS:
                toks.append(('term',t))
            elif t in FIXED_TOKENS:
                toks.append(('fixed',t))
            elif t.startswith('<……'):
                toks.append(('fixed',t))
            else:
                toks.append(('unknown',t))
        elif t.startswith('{TX:'):
            toks.append(('tx',t))
        elif re.fullmatch(r'[A-Za-z0-9]+',t):
            toks.append(('word',t))
        else:
            toks.append(('char',t))
    if s[pos:].strip()=='' and pos<len(s):
        toks.append(('space', len(s)-pos))
    # merge spaces, build atoms
    atoms=[]; i=0
    def add_space(n):
        if n<=0: return
        # collapse multiple spaces to one in prose
        if atoms and atoms[-1].kind=='space':
            return
        atoms.append(Atom('space',' ',n,0,set()))
    while i<len(toks):
        kind,val=toks[i]
        if kind=='space': add_space(val); i+=1
        elif kind=='para': atoms.append(Atom('para',val,0,0,set())); i+=1
        elif kind=='term': atoms.append(Atom('term',val,0,0,set())); i+=1
        elif kind=='fixed':
            w,t=FIXED_TOKENS.get(val,(6,6)); atoms.append(Atom('fixed',val,w,t,set())); i+=1
        elif kind=='tx':
            atoms.append(Atom('tx',val,7,7,set())); i+=1
        elif kind=='unknown':
            atoms.append(Atom('unknown',val,4,4,set())); i+=1
        elif kind=='word':
            # split word if too long? keep whole; normal names <=10
            atoms.append(Atom('ascii',val,len(val),len(val),set(val))); i+=1
        else:
            if normalize_punct and val in PUNCT_MAP:
                c=PUNCT_MAP[val]; atoms.append(Atom('ascii',c,1,1,{c},is_punct=True))
            elif val in PUNCT_MAP:
                c=PUNCT_MAP[val]; atoms.append(Atom('ascii',c,1,1,{c},is_punct=True))
            elif ord(val[0])>127:
                atoms.append(Atom('cjk',val,2,4,{val},is_punct=(val in '，。！？：；、】」』）”’…—')))
            else:
                atoms.append(Atom('ascii',val,1,1,{val},is_punct=(val in ',.!?:;()')))
            i+=1
    # cleanup duplicate para/term spacing
    # drop spaces that are unnecessary between CJK/fixed tokens, keep spaces around ASCII words
    out=[]
    for idx,a in enumerate(atoms):
        if a.kind=='space' and out and idx+1<len(atoms):
            prev=out[-1]; nxt=atoms[idx+1]
            if prev.kind in ('cjk','fixed') and nxt.kind in ('cjk','fixed'):
                continue
            if nxt.is_punct:
                continue
        if a.kind=='space' and (not out or out[-1].kind in ('space','para')): continue
        out.append(a)
    while out and out[-1].kind=='space': out.pop()
    return out

def escape_atom(a):
    if a.kind=='cjk': return a.text
    if a.kind=='ascii': return a.text
    if a.kind=='word': return a.text
    if a.kind=='space': return ' '
    return a.text

def layout_block(translation, terminal='', prompt_reserve=False, max_cols=18, max_lines=2, budget_tiles=56, budget_entries=48, allow_overflow_terminal=True):
    """Auto-wrap translated text into pages with <CNPAGE> and <NEXT> tokens.
    terminal: source-derived terminal token string (e.g. '<DONE>' or '<DEXEND>').
    prompt_reserve: shrink last line width to 16 if terminal is PROMPT."""
    atoms=atoms_from_text(translation, drop_breaks=True, ignore_paras=True)
    # strip any terminal tokens from content (re-added from source)
    atoms=[a for a in atoms if a.kind!='term']
    # if translation contains paragraph markers, use as forced page breaks; else create one paragraph
    # Split at para markers
    paragraphs=[]; cur=[]
    for a in atoms:
        if a.kind=='para':
            if cur: paragraphs.append(cur); cur=[]
        else: cur.append(a)
    if cur: paragraphs.append(cur)
    if not paragraphs: paragraphs=[[]]
    out=[]  # list of pages; each page list of lines; each line list of atoms
    pages=[]
    state={'lines':[], 'line':[], 'width':0, 'cn':set(), 'ascii':set(), 'dyn':0, 'entries_dyn':0}
    def new_page():
        if state['lines'] or state['line']:
            if state['line']: state['lines'].append(state['line'])
            pages.append(state['lines'])
        state.update({'lines':[], 'line':[], 'width':0, 'cn':set(), 'ascii':set(), 'dyn':0, 'entries_dyn':0})
    def new_line():
        if state['line']:
            state['lines'].append(state['line'])
            state['line']=[]; state['width']=0
    def page_cost(cn,ascii_,dyn):
        tiles=4*len(cn)+len(ascii_)+dyn
        entries=len(cn)+len(ascii_)+dyn  # dyn counted as tiles upper bound for entries is also safe
        return tiles,entries
    def fits_page(a):
        cn=set(state['cn']); asc=set(state['ascii']); dyn=state['dyn']
        if a.kind=='cjk': cn.add(a.chars.pop() if False else list(a.chars)[0])
        elif a.kind=='ascii': asc |= a.chars
        elif a.kind in ('fixed','tx','unknown','word'): dyn += a.tile
        elif a.kind=='space': pass
        t,e=page_cost(cn,asc,dyn)
        return t<=budget_tiles and e<=budget_entries
    def commit_page_atoms(a):
        if a.kind=='cjk': state['cn'] |= a.chars
        elif a.kind=='ascii': state['ascii'] |= a.chars
        elif a.kind in ('fixed','tx','unknown'): state['dyn'] += a.tile
        elif a.kind=='word': state['dyn'] += a.tile
    def add(a, is_last=False):
        # paragraph break handled outside
        if a.kind=='space':
            if not state['line']: return
        if not fits_page(a):
            new_page()
        w=a.width
        limit=max_cols
        if is_last and prompt_reserve and terminal.endswith('<PROMPT>') and not state['lines'] and False:
            limit=16
        # prompt reserve on the final line: handled after layout by reflow? use conservative 16 for all lines ending with prompt
        if state['width']+w > limit and state['line']:
            # kinsoku: if punctuation, keep it with previous char on new line
            if a.is_punct and len(state['line'])>1:
                prev=state['line'].pop(); state['width']-=prev.width
                new_line(); state['line'].append(prev); state['width']+=prev.width
            else:
                # avoid splitting an ascii word; word is atom anyway
                new_line()
            if not fits_page(a):
                new_page()
        if len(state['lines'])>=max_lines:
            new_page()
        if a.kind=='space' and not state['line']: return
        state['line'].append(a); state['width']+=a.width
        commit_page_atoms(a)
    # main layout
    all_paras=[p for p in paragraphs]
    for pi,p in enumerate(all_paras):
        if pi>0:
            # forced paragraph page break
            new_page()
        for idx,a in enumerate(p):
            is_last_atom=(pi==len(all_paras)-1 and idx==len(p)-1)
            add(a, is_last=is_last_atom)
    # finalize last page/line
    if state['line']:
        state['lines'].append(state['line']); state['line']=[]; state['width']=0
    if state['lines']:
        pages.append(state['lines'])
    if not pages: pages=[[]]
    # prompt reserve: if prompt_reserve and last page last line width >16, reflow last line tail to a new page
    if prompt_reserve and terminal.endswith('<PROMPT>') and pages:
        # recompute last line width; if >16, move trailing atoms until <=16
        last=pages[-1][-1] if pages[-1] else []
        def lw(line): return sum(x.width for x in line)
        if lw(last)>16:
            # strip spaces at end
            while last and last[-1].kind=='space': last.pop()
            moved=[]
            while last and lw(last)>16:
                moved.insert(0,last.pop())
            # trim leading spaces of moved
            while moved and moved[0].kind=='space': moved.pop(0)
            if last:
                # if moving created empty last line only, keep page; new page for moved
                pages.append([moved] if moved else [[]])
            else:
                # can't fit; put everything back (will overlap arrow minimally)
                last.extend(moved)
    # build token string
    def atoms_str(line):
        return ''.join(escape_atom(a) for a in line)
    parts=[]
    for pg_i,pg in enumerate(pages):
        if pg_i>0: parts.append('<CNPAGE>')
        lines=[atoms_str(line) for line in pg]
        # if page empty, just nothing
        for li,line_s in enumerate(lines):
            if li>0: parts.append('<NEXT>')
            parts.append(line_s)
    text=''.join(parts)
    # append terminal suffix (source derived)
    if terminal: text += terminal
    return text, len(pages)

def terminal_from_source(src_text):
    # find terminal marker and any trailing control tokens after it
    m=None
    for t in TERMINALS:
        i=src_text.rfind(t)
        if i>=0 and (m is None or i>m[0]): m=(i,t)
    if not m: return ''
    # suffix from terminal to end, but drop '<END>'
    return src_text[m[0]:].replace('<END>','')
