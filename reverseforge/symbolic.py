"""Bounded symbolic comparison of explicitly supplied bit-vector models (never binary execution)."""
from pathlib import Path
import json
from .evidence import load_object, digest_object


def compare(spec, *, authorized, timeout_ms=2000):
    if not authorized:
        raise ValueError('Explicit permission required')
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 5000:
        raise ValueError('Timeout must be 1–5000 ms')
    doc = load_object(Path(spec), 65536)
    if set(doc) != {'width', 'baseline', 'candidate'} or type(doc['width']) is not int or doc['width'] not in (8, 16, 32, 64):
        raise ValueError('Expected width (8/16/32/64), baseline and candidate')
    width = doc['width']
    try:
        import z3
    except ImportError as e:
        raise ValueError('Install the optional symbolic extra: pip install -e .[symbolic]') from e
    x = z3.BitVec('x', width)
    nodes = 0
    def expr(node, depth=0):
        nonlocal nodes
        nodes += 1
        if depth > 24 or nodes > 256 or not isinstance(node, dict):
            raise ValueError('Expression limit exceeded or invalid node')
        if node == {'var': 'x'}:
            return x
        if set(node) == {'const'} and type(node['const']) is int and 0 <= node['const'] < 2**width:
            return z3.BitVecVal(node['const'], width)
        if set(node) != {'op', 'args'} or not isinstance(node['op'], str) or not isinstance(node['args'], list):
            raise ValueError('Invalid expression node')
        op = node['op']; args = node['args']
        if op == 'ite_ult' and len(args) == 4:
            a,b,c,d = (expr(n, depth+1) for n in args)
            return z3.If(z3.ULT(a,b),c,d)
        ops = {'add': lambda a,b:a+b, 'sub': lambda a,b:a-b, 'mul': lambda a,b:a*b,
               'and': lambda a,b:a&b, 'or': lambda a,b:a|b, 'xor': lambda a,b:a^b}
        if op not in ops or len(args) != 2:
            raise ValueError('Unsupported operation or arity')
        return ops[op](*(expr(n, depth+1) for n in args))
    a,b = expr(doc['baseline']), expr(doc['candidate'])
    solver = z3.Solver(); solver.set(timeout=timeout_ms); solver.add(a != b)
    result = solver.check()
    out = {'schema_version':1, 'spec_sha256':digest_object(doc), 'width':width, 'solver':z3.get_version_string(),
           'timeout_ms':timeout_ms, 'query':'exists x: baseline(x) != candidate(x)',
           'scope':'Single unsigned bit-vector input; modular arithmetic and explicit models only. No binary recovery or proof about unmodeled program behavior.'}
    if result == z3.sat:
        model = solver.model()
        out.update(status='different', counterexample={k:model.eval(v,model_completion=True).as_long() for k,v in [('x',x),('baseline',a),('candidate',b)]})
    elif result == z3.unsat:
        out.update(status='equivalent_in_model')
    else:
        out.update(status='unknown', reason=solver.reason_unknown())
    return out
