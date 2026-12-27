"""Compare the form of two C or C++ sources beyond raw text. Never proves equivalence."""
import re
from pathlib import PurePosixPath

SUPPORTED={".c",".h",".cpp",".hpp"}
_TOKEN=re.compile(r"""(?P<space>[ \t\f\v]+|\\\r?\n)|(?P<line>\r?\n)|(?P<comment>//[^\n]*|/\*.*?\*/)
|(?P<text>(?:u8|[uUL])?"(?:\\.|[^"\\\n])*"|(?:u8|[uUL])?'(?:\\.|[^'\\\n])+')
|(?P<number>\.?[0-9](?:[eEpP][+-]|[0-9A-Za-z_.]|'(?=[0-9A-Fa-f]))*)|(?P<name>[A-Za-z_]\w*)
|(?P<mark>\#\#|<<=|>>=|<=>|\.\.\.|->\*|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^]=|::|\.\*|[^\sA-Za-z0-9_])""",re.X|re.S|re.A)
_RAW=re.compile(r'(?:u8|[uUL])?R"')
_KEYWORDS=frozenset("""auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while _Bool _Alignas _Alignof _Atomic _Generic _Noreturn _Static_assert _Thread_local
alignas alignof and and_eq asm bitand bitor bool catch char8_t char16_t char32_t class compl concept const_cast consteval constexpr constinit decltype delete dynamic_cast explicit export false friend mutable namespace new noexcept not not_eq nullptr operator or or_eq private protected public reinterpret_cast requires static_assert static_cast template this thread_local throw true try typeid typename using virtual wchar_t xor xor_eq""".split())

def tokens(source):
    """Code tokens as (kind, text). Comments and layout go; preprocessor line ends stay."""
    if not isinstance(source,str) or len(source)>200000:raise ValueError("Source size cap")
    out=[];pos=0;directive=False;fresh=True
    while pos<len(source):
        if _RAW.match(source,pos) and not (pos and (source[pos-1].isalnum() or source[pos-1]=="_")):raise ValueError("Raw string literals are not supported")
        m=_TOKEN.match(source,pos)
        if not m:raise ValueError("Unrecognized source text")
        pos=m.end();kind=m.lastgroup;text=m.group()
        if kind=="line":
            if directive:out.append(("end","\n"))
            directive=False;fresh=True
        elif kind not in ("space","comment"):
            if fresh and text=="#":directive=True
            fresh=False;out.append((kind,text))
    if directive:out.append(("end","\n"))
    return out

def functions(rows):
    """Top-level function definitions by name: a name, balanced parentheses, then a body."""
    found={};i=0;depth=0;signature=0
    while i<len(rows):
        text=rows[i][1] if rows[i][0] in ("mark","end") else ""
        if text=="{":depth+=1
        elif text=="}":depth=max(0,depth-1)
        if depth==0 and text in (";","}","\n"):signature=i+1
        if depth==0 and rows[i][0]=="name" and rows[i][1] not in _KEYWORDS and i+1<len(rows) and rows[i+1]==("mark","("):
            j=i+1;level=0
            while j<len(rows):
                level+=(rows[j]==("mark","("))-(rows[j]==("mark",")"));j+=1
                if not level:break
            if j<len(rows) and rows[j]==("mark","{"):
                k=j;level=0
                while k<len(rows):
                    level+=(rows[k]==("mark","{"))-(rows[k]==("mark","}"));k+=1
                    if not level:break
                name=rows[i][1]
                found[name]=None if name in found else rows[signature:k]  # Overloads are not paired up.
                i=signature=k;continue
        i+=1
    return found

def _relation(a,b):
    if a==b:return "identical_tokens",{}
    if len(a)!=len(b):return "different_structure",{}
    forward={};back={}
    for (ka,ta),(kb,tb) in zip(a,b):
        if ka!=kb or (ka!="name" and ta!=tb):return "different_structure",{}
        if ka!="name":continue
        if (ta in _KEYWORDS or tb in _KEYWORDS) and ta!=tb:return "different_structure",{}
        if forward.setdefault(ta,tb)!=tb or back.setdefault(tb,ta)!=ta:return "different_structure",{}
    return "consistent_renaming",{k:v for k,v in forward.items() if k!=v}

def compare_sources(path,left,right):
    if left==right:return {"form":"identical_text","renames":{},"functions":[]}
    if PurePosixPath(path).suffix not in SUPPORTED:return {"form":"not_compared","reason":"C and C++ only","renames":{},"functions":[]}
    try:a=tokens(left);b=tokens(right)
    except ValueError as e:return {"form":"not_compared","reason":str(e),"renames":{},"functions":[]}
    form,renames=_relation(a,b);rows=[]
    fa=functions(a);fb=functions(b)
    for name in sorted(set(fa)|set(fb)):
        if name not in fb:state="only_left"
        elif name not in fa:state="only_right"
        elif fa[name] is None or fb[name] is None:state="overloaded_not_compared"
        else:state=_relation(fa[name],fb[name])[0]
        rows.append({"name":name,"form":state})
    # A rename can point a call or type at something else, so the reviewer sees every pair.
    return {"form":form,"renames":dict(sorted(renames.items())[:200]),"functions":rows[:200]}
