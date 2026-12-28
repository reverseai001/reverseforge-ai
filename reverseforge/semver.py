"""Semantic versions and npm-style ranges, as the SemanticVersioning library used by BepInEx 6 reads them."""
import re

_PRE=r"(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*"
_FULL=re.compile(rf"\s*v?(\d{{1,9}})\.(\d{{1,9}})\.(\d{{1,9}})(?:-({_PRE}))?(?:\+[0-9A-Za-z.-]+)?\s*",re.A)
_SHORT=re.compile(r"(\d{1,9})\.(\d{1,9})(?:\.(\d{1,9}))?(?:\.\d{1,9})?",re.A)
_PART=re.compile(rf"v?(\d{{1,9}}|[xX*])(?:\.(\d{{1,9}}|[xX*])(?:\.(\d{{1,9}}|[xX*])(?:-({_PRE}))?(?:\+[0-9A-Za-z.-]+)?)?)?",re.A)

def _key(numbers,pre=None):
    # A release sorts after its own pre-releases; numeric identifiers sort before text ones.
    return (*numbers,(1,) if pre is None else (0,*((0,int(p),"") if p.isdigit() else (1,0,p) for p in pre.split("."))))

def parse(text):
    """Sort key of a version, or None. A plugin may also use two or four numbers; the fourth is dropped."""
    if not isinstance(text,str):return None
    if m:=_FULL.fullmatch(text):return _key(tuple(map(int,m.group(1,2,3))),m[4])
    if m:=_SHORT.fullmatch(text):return _key((int(m[1]),int(m[2]),int(m[3] or 0)))
    return None

def _part(text):
    m=_PART.fullmatch(text)
    if not m:raise ValueError("Unsupported version range")
    numbers=[]
    for v in m.group(1,2,3):
        if v is None or not v.isdigit():break
        numbers.append(int(v))
    return numbers,m[4] if len(numbers)==3 else None

def _pad(n):return tuple(n+[0]*(3-len(n)))
def _next(n):return _pad(n[:-1]+[n[-1]+1])

def _terms(op,text):
    """Comparators (operator, key, base that allows pre-releases) for one term."""
    n,pre=_part(text);low=(">=",_key(_pad(n),pre),_pad(n) if pre else None)
    if not n:
        if op in ("","=",">=","<=","^","~"):return []
        raise ValueError("Unsupported version range")
    if op in ("","="):return [("=",*low[1:])] if len(n)==3 else [low,("<",_key(_next(n)),None)]
    if op==">=":return [low]
    if op==">":return [(">",*low[1:])] if len(n)==3 else [(">=",_key(_next(n)),None)]
    if op=="<":return [("<",*low[1:])]
    if op=="<=":return [("<=",*low[1:])] if len(n)==3 else [("<",_key(_next(n)),None)]
    if op=="~":return [low,("<",_key(_next(n[:2])),None)]
    at=next((i for i,v in enumerate(n) if v),len(n)-1);return [low,("<",_key(_next(n[:at+1])),None)]

def satisfies(version,range_text):
    """True or False, or None when either side is not understood."""
    v=parse(version)
    if v is None or not isinstance(range_text,str) or len(range_text)>500:return None
    try:
        groups=[]
        for text in range_text.split("||"):
            text=text.strip()
            if m:=re.fullmatch(r"(\S+)\s+-\s+(\S+)",text):groups.append(_terms(">=",m[1])+_terms("<=",m[2]));continue
            rest=re.sub(r"(>=|<=|[<>=~^])\s+",r"\1",text);groups.append([t for w in rest.split() for t in _terms(*re.fullmatch(r"(>=|<=|[<>=~^]?)(.+)",w,re.S).groups())])
    except (ValueError,AttributeError):return None
    test={"=":lambda a,b:a==b,">":lambda a,b:a>b,">=":lambda a,b:a>=b,"<":lambda a,b:a<b,"<=":lambda a,b:a<=b}
    pre=v[3]!=(1,)
    return any(all(test[o](v,k) for o,k,_ in g) and (not pre or any(b==v[:3] for _,_,b in g)) for g in groups)
