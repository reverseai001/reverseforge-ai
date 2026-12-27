"""Maven version ordering and ranges, as used by Forge and NeoForge metadata.

Independent implementation of the documented ComparableVersion rules (Maven 3.9).
"""
import re

_QUALIFIERS=("alpha","beta","milestone","rc","snapshot","","sp")
_ALIAS={"ga":"","final":"","release":"","cr":"rc"}
_SHORT={"a":"alpha","b":"beta","m":"milestone"}

def _word(text,before_digit=False):
    if before_digit:text=_SHORT.get(text,text)
    return _ALIAS.get(text,text)

def _rank(word):
    return (str(_QUALIFIERS.index(word)) if word in _QUALIFIERS else f"{len(_QUALIFIERS)}-{word}")

def _null(item):
    return item==0 if isinstance(item,int) else item==[] if isinstance(item,list) else _rank(item)=="5"

def parse(text):
    """Return nested lists: ints, qualifier strings and sub-lists after a hyphen or letter/digit change."""
    if not isinstance(text,str) or not 0<len(text)<=128 or not text.isascii() or any(ord(c)<33 for c in text):raise ValueError("Invalid version text")
    root=[];stack=[root];current=root;digit=False;start=0;text=text.lower()
    def deeper():
        nonlocal current
        child=[];current.append(child);current=child;stack.append(child)
    def item(raw):return int(raw) if digit else _word(raw)
    for i,c in enumerate(text):
        if c in ".-":
            current.append(0 if i==start else item(text[start:i]));start=i+1
            if c=="-":deeper()
        elif c.isdigit():
            if not digit and i>start:
                if current:deeper()
                current.append(_word(text[start:i],True));start=i;deeper()
            digit=True
        else:
            if digit and i>start:
                current.append(int(text[start:i]));start=i;deeper()
            digit=False
    if len(text)>start:
        if not digit and current:deeper()
        current.append(item(text[start:]))
    for rows in reversed(stack):
        for i in range(len(rows)-1,-1,-1):
            if _null(rows[i]):del rows[i]
            elif not isinstance(rows[i],list):break
    return root

def _cmp(a,b):
    if a is None:return 0 if b is None else -_cmp(b,None)
    if isinstance(a,int):
        if b is None:return int(a!=0)
        return (a>b)-(a<b) if isinstance(b,int) else 1
    if isinstance(a,str):
        if b is None:return (_rank(a)>"5")-(_rank(a)<"5")
        return -1 if not isinstance(b,str) else (_rank(a)>_rank(b))-(_rank(a)<_rank(b))
    if b is None:return next((r for r in (_cmp(x,None) for x in a) if r),0)
    if isinstance(b,int):return -1
    if isinstance(b,str):return 1
    for i in range(max(len(a),len(b))):
        r=_cmp(a[i] if i<len(a) else None,b[i] if i<len(b) else None)
        if r:return r
    return 0

def compare(a,b):return _cmp(parse(a),parse(b))

def parse_range(text):
    """Return a list of (low, low_inclusive, high, high_inclusive), or None when every version is accepted.

    A bare version such as "1.0" is a Maven recommendation, not a restriction.
    """
    if not isinstance(text,str) or len(text)>512:raise ValueError("Invalid version range")
    text="".join(text.split())
    if text in ("","*") or not re.search(r"[\[\](),]",text):
        if text not in ("","*"):parse(text)
        return None
    out=[];pos=0
    while pos<len(text):
        m=re.compile(r"([\[(])([^\[\](),]*)(?:(,)([^\[\](),]*))?([\])])(,?)").match(text,pos)
        if not m or (m.end()==len(text))==bool(m.group(6)):raise ValueError("Invalid Maven range")
        left,low,comma,high,right,_=m.groups();pos=m.end()
        if not comma:
            if left!="[" or right!="]" or not low:raise ValueError("Exact Maven range must be [version]")
            high=low
        for v in (low,high):
            if v:parse(v)
        if low and high and (compare(low,high)>0 or (compare(low,high)==0 and (left+right)!="[]")):raise ValueError("Empty Maven range")
        if out and (out[-1][2] is None or not low or compare(low,out[-1][2])<0):raise ValueError("Overlapping Maven ranges")
        out.append((low or None,left=="[",high or None,right=="]"))
    return out

def contains(ranges,version):
    parse(version)
    if ranges is None:return True
    for low,li,high,hi in ranges:
        if low is not None:
            c=compare(version,low)
            if c<0 or (c==0 and not li):continue
        if high is not None:
            c=compare(version,high)
            if c>0 or (c==0 and not hi):continue
        return True
    return False
