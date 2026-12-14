"""Pure, offline cable validation. A row is anchored to a source contact."""
import json
from pathlib import Path
from collections import Counter
from eda import extract, pcb_path


def load(file):
    path = Path(file)
    spec = json.loads(path.read_text(encoding='utf8'))
    boards = {}
    for board, info in spec['boards'].items():
        boards[board] = extract(pcb_path(path.parent/info['file'], info.get('pcb')))
    return spec, boards


def endpoints(spec, boards, key):
    board, ref = key.split('/')
    pins = boards[board][ref]
    if sorted(pins) != list(range(1,len(pins)+1)):
        raise ValueError(f'{key} 须使用从 1 开始的连续针号')
    out = []
    for i,p in sorted(pins.items()):
        roles = spec['boards'][board].get('roles',{})
        role = roles.get(p['net'],p['net'])
        out.append(dict(p, port=key, pin=i, role=role,
                        constraint=spec['rules'].get(role,{})))
    return out


def order(c,n):
    if c['kind']=='wire':
        m=c.get('map')
        if m is None:
            return [None]*n,'缺少线芯对应表'
        if len(m)!=n or any(type(v)!=int or not 0<=v<=n for v in m):
            raise ValueError('线序表长度或范围错误，断线请填 0')
        if any(v and m.count(v)>1 for v in m):
            raise ValueError('点对点线束不允许重复目标')
        return m,''
    if c['kind']!='ffc':
        raise ValueError('未知线束类型')
    # Normalized relative to a flat cable viewed from its marked face.
    flip=False
    for k,opts in [('a1',['left','right']),('b1',['left','right']),
                   ('aView',['front','back']),('bView',['front','back']),
                   ('contacts',['same','opposite'])]:
        if c.get(k) not in opts:
            return [None]*n, f'方向信息缺失或不合法 · {k}'
        flip ^= c[k]==opts[1]
    return list(range(n,0,-1) if flip else range(1,n+1)),''


def judge(a,b,missing):
    if missing:
        return 'unknown',missing
    if b is None:
        return 'fail','必要连接断开'
    if not a['net'] or not b['net']:
        return 'unknown','焊盘没有网络'
    x,y=a['constraint'],b['constraint']
    if not x.get('function') or not y.get('function'):
        return 'unknown','接口功能未声明'
    if x['function']!=y['function']:
        if {x['function'],y['function']}=={'POWER','GND'}:
            return 'fail','电源与地错接'
        return 'fail','信号功能不匹配'
    if x['function']=='GND':
        return 'ok','地线匹配'
    if x.get('io')==y.get('io')=='out':
        return 'fail','两端均为输出'
    if x.get('io')==y.get('io')=='in':
        return 'fail','两端均为输入'
    if not all(i.get('io') in ('in','out','io') for i in [x,y]):
        return 'unknown','缺少引脚方向约束'
    if x['io']=='in' or y['io']=='out':
        x,y=y,x
    if not x.get('v') or not y.get('v'):
        return 'unknown','电压范围未声明'
    lo,hi=x['v']
    low,high=y['v']
    if not all(type(v) in (float,int) and abs(v)<1e6 for v in (lo,hi,low,high)) or lo>hi or low>high:
        raise ValueError('电压范围无效')
    if lo<low or hi>high or (x['io']==y['io']=='io' and x['v']!=y['v']):
        return 'fail',f'电压不兼容 · {lo}–{hi} / {low}–{high} V'
    return 'ok','功能与电压范围匹配'


def check(spec,boards):
    rows=[]
    names,used=set(),set()
    for c in spec['cables']:
        name=c['id']
        if name in names or not name:
            raise ValueError('线束编号重复或为空')
        names.add(name)
        for key in ('a','b'):
            if c[key] in used:
                raise ValueError('连接器重复占用 '+c[key])
            used.add(c[key])
        a,b=[endpoints(spec,boards,c[k]) for k in ('a','b')]
        if len(a)!=len(b):
            raise ValueError(name+' 两端针数不一致')
        mapping,missing=order(c,len(a))
        for p,j in zip(a,mapping):
            q=b[j-1] if j else None
            state,reason=judge(p,q,missing)
            rows.append(dict(cable=name,kind=c['kind'],a=p,b=q,target=c['b'],
                             state=state,reason=reason))
    if not rows:
        raise ValueError('没有待检路径')
    return dict(title=spec['title'],rows=rows,counts=dict(Counter(r['state'] for r in rows)))


def diff(old,new):
    def index(report):
        return {(r['cable'],r['a']['pin']):r for r in report['rows']}
    def signature(row):
        if not row:
            return None
        def pin(p):
            return {k:v for k,v in p.items() if k not in ('line','source')} if p else None
        return pin(row['a']),pin(row['b']),row['target'],row['state'],row['reason']
    x,y=index(old),index(new)
    return [dict(cable=k[0],pin=k[1],before=x.get(k),after=y.get(k))
            for k in sorted(x.keys()|y.keys()) if signature(x.get(k))!=signature(y.get(k))]
