"""Answers from examples, with plain arithmetic: pictures that look like known ones, groups of pictures that look alike, and which few a person should name.

    nearest(known, answers, new)     what the closest known pictures are called, and how clearly
    limits(...)                      from which clearness on an answer may be given, out of pictures that were not learned from
    groups(rows)                     pictures that look alike, each group with the one that stands for it
    spread(known, answers, new)      the words of a person for the pictures that look like the ones they named, and only for those

An answer that is not clear is no answer. Three sets never mix: examples, pictures that set the limits, pictures that measure."""
import numpy as np

NEAR=8;SHARP=.07  # neighbours that vote, and how fast a vote loses weight with its distance
def nearest(known,answers,new,*,near=NEAR,sharp=SHARP,without=None):
    """[(answer, share of the votes from 0 to 1, likeness of its closest example, which one)] for each row of new. Each answer votes with its own closest examples and counts alike, however many of it are known: a material with few examples can win.
    without: for each new row, rows of known that must not vote (the picture itself)."""
    answers=np.asarray(answers,object);names=sorted({a for a in answers if a is not None});out=[]
    if not names or not len(new):return [(None,0.,0.,None)]*len(new)
    at=[np.flatnonzero(answers==n) for n in names]
    for i in range(0,len(new),2048):
        s=new[i:i+2048]@known.T
        if without is not None:
            for r,w in enumerate(without[i:i+2048]):s[r,w]=-1
        score=np.stack([np.sort(s[:,a],1)[:,-min(near,len(a)):].mean(1)*.5+s[:,a].max(1)*.5 for a in at],1)
        e=np.exp((score-score.max(1,keepdims=True))/sharp);e/=e.sum(1,keepdims=True);top=e.argmax(1)
        for r,t in enumerate(top):j=at[t][s[r,at[t]].argmax()];out.append((names[t],float(e[r,t]),float(s[r,j]),int(j)))
    return out
def limits(told,truth,*,right=.95,least=12):
    """{answer: (share, likeness)}: the lowest limits above which at least `right` of the answers were right. An answer that was too seldom, or never that good, gets none and is never given."""
    out={}
    for n in sorted({t[0] for t in told if t[0]}):
        v=[(t[1],t[2],t[0]==w) for t,w in zip(told,truth) if t[0]==n];best=None
        for like in sorted({round(x[1],2) for x in v}|{0.}):
            w=sorted((x for x in v if x[1]>=like),key=lambda x:-x[0]);ok=np.cumsum([x[2] for x in w]) if w else ()
            for k in range(len(w),least-1,-1):
                if ok[k-1]/k>=right and (k==len(w) or w[k][0]<w[k-1][0]):
                    if best is None or k>best[0]:best=(k,round(float(w[k-1][0]),4),like)
                    break
        if best:out[n]=(best[1],best[2])
    return out
def strictest(*many):
    """Limits that hold in every kind of collection they were measured in: of each answer the highest. An answer that one collection heard often and never found right enough is given in none. many: (limits, {answer: how often it was said there})."""
    out={}
    for n in {n for l,_ in many for n in l}:
        v=[l.get(n) for l,said in many if n in l or said.get(n,0)>=12]
        if all(v):out[n]=(max(x[0] for x in v),max(x[1] for x in v))
    return out
def clear(told,limit):
    """The answer if it is above its limits, else None."""
    a,share,like,_=told;x=limit.get(a);return a if x and share>=x[0] and like>=x[1] else None

# ---- groups

def groups(rows,alike,*,weight=None):
    """For each row the number of its group, and the rows that stand for the groups, the largest group first. Each time the picture that looks like the most pictures without a group takes them all, so nobody is in a group only through a chain of others."""
    n=len(rows);of=np.full(n,-1);stand=[];w=np.ones(n,np.float32) if weight is None else np.asarray(weight,np.float32)
    if not n:return of,stand
    count=np.zeros(n,np.float32)
    for i in range(0,n,2048):count[i:i+2048]=(rows[i:i+2048]@rows.T>=alike)@w
    left=np.ones(n,bool)
    while left.any():
        c=np.where(left,count,-1);k=int(c.argmax())
        if c[k]<=1.0001*w[k]:  # the rest stands alone
            for j in np.flatnonzero(left):of[j]=len(stand);stand.append(int(j))
            break
        new=np.flatnonzero(left&(rows@rows[k]>=alike))
        if k not in new:new=np.append(new,k)
        of[new]=len(stand);stand.append(k);left[new]=False
        for i in range(0,len(new),2048):count-=(rows@rows[new[i:i+2048]].T>=alike)@w[new[i:i+2048]]
    return of,stand
def choose(rows,count,alike,*,known=None,weight=None):
    """Which pictures a person should name, so that few words reach many: the ones that stand for the largest groups of what no example is like yet. [(row, how many it stands for)]"""
    n=len(rows);open_=np.ones(n,bool)
    if known is not None and len(known):
        for i in range(0,n,2048):open_[i:i+2048]=(rows[i:i+2048]@known.T).max(1)<alike
    at=np.flatnonzero(open_);of,stand=groups(rows[at],alike,weight=None if weight is None else np.asarray(weight)[at]);size=np.bincount(of,minlength=len(stand)) if len(at) else []
    return [(int(at[s]),int(size[i])) for i,s in enumerate(stand[:count])]

# ---- the words of a person, for what looks the same

# Measured with 30 to 120 named pictures (docs/BENCHMARK.md, 50). What a thing is shows in its whole shape: as like as .6 and ahead of every other word by .08. Materials look like each other, so there the
# lead counts: with .08 half of the words were wrong in the terrain of a real game. With fewer than FEW different words a lead says little (what is it ahead of?), so a word goes only to what looks the SAME.
RULE={"object":(.6,.08),"stuff":(.5,.2),"fine":(.5,.2)};GROUP=.7;FEW=4;SAME=.8;MOST_EACH=400;RIGHT=.9;ENOUGH=10;STRICT=.5
def _closest(known,answers,names,new,own=False):
    """For each row of new: how like the closest example of each word is."""
    s=new@known.T
    if own:np.fill_diagonal(s,-1)
    return np.stack([np.where(answers==n,s,-1).max(1) for n in names],1),s
def own_limit(known,answers,ask="object"):
    """Whether the examples of the person agree with each other: each one is asked as if it had no word yet. Where fewer than 90 of 100 would be right, a larger lead is asked for. ((likeness, lead) or None when no lead helps, (share that was right, of how many) or None when there are too few to know)"""
    answers=np.asarray(answers,object);n=len(answers);like,apart=RULE[ask];best=None;names=sorted(set(answers))
    if len(names)<FEW:like=max(like,SAME)
    if n<2 or len(names)<2:return (like,apart),None
    per,_=_closest(known,answers,names,known,own=True);o=np.sort(per,1);top=o[:,-1];lead=top-o[:,-2];ok=np.array([names[i] for i in per.argmax(1)],object)==answers
    for t in np.arange(apart,STRICT,.02):
        v=(top>=like)&(lead>=t)
        if v.sum()<ENOUGH:break
        best=(float(ok[v].mean()),int(v.sum()))
        if best[0]>=RIGHT:return (like,float(t)),best
    return ((like,apart),None) if best is None else (None,best)
def second(rows,answers,new,*,near=5):
    """What the public examples would say of each row, with no claim that it is right: the word whose closest examples are the most like it."""
    answers=np.asarray(answers,object);names=sorted(set(answers));at=[np.flatnonzero(answers==n) for n in names];out=[]
    for i in range(0,len(new),2048):s=new[i:i+2048]@rows.T;out+=[names[j] for j in np.stack([np.sort(s[:,a],1)[:,-near:].mean(1) for a in at],1).argmax(1)]
    return out
def spread(known,answers,new,*,rule=RULE["object"],most=MOST_EACH,public=None):
    """(given, in_conflict): {row of new: (answer, likeness, which example)}, and the rows that look the same as two examples with different answers. Only straight from an example, never from something that was itself only spread.
    public: (rows, answers) of public examples. What a person did not name yet cannot be a rival of what they named, and cloth became wood where no cloth had been named. So a word goes on only where the public examples point to it too; a word that they do not know needs a picture that looks the SAME."""
    answers=np.asarray(answers,object);names=sorted(set(answers));given={};conflict={}
    if rule is None or not len(known) or not len(new):return given,conflict
    of=[];like,apart=rule
    there=set(public[1]) if public else ();also=second(*public,new) if public and len(public[0]) else None
    for i in range(0,len(new),2048):
        per,s=_closest(known,answers,names,new[i:i+2048])
        for r in range(len(s)):
            o=np.argsort(-per[r]);a=float(per[r,o[0]]);b=float(per[r,o[1]]) if len(o)>1 else -1.
            if a<like:continue
            if a-b<apart:
                if b>=SAME:conflict[i+r]=(names[o[0]],names[o[1]],a,b)  # anything less is no conflict, only no answer: others may still know it
                continue
            if also is not None and (a<SAME if names[o[0]] not in there else also[i+r]!=names[o[0]]):continue
            of.append((a,i+r,names[o[0]],int(np.where(answers==names[o[0]],s[r],-1).argmax())))
    many={}
    for a,r,n,j in sorted(of,key=lambda x:(-x[0],x[1])):
        if many.get(j,0)<most:many[j]=many.get(j,0)+1;given[r]=(n,a,j)
    return given,conflict
