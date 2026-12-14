"""Read JLCEDA Pro V3 record streams without modifying the source."""
import json
from pathlib import Path
from collections import defaultdict


def pcb_path(path, board=None):
    path = Path(path)
    if path.suffix == '.eprj3' and path.is_file():
        path = path.parent
    if path.is_dir():
        files = [p for p in (path/'pcb').glob('*.epcb2') if not board or p.stem == board]
        if len(files) != 1:
            raise ValueError(f'{path.name}: 请用 pcb 指定唯一 PCB 名称，找到 {len(files)} 个')
        return files[0]
    if path.suffix != '.epcb2':
        raise ValueError('需要 .epcb2 或 .eprj3 工程')
    return path


def records(path):
    # Decode the first object instead of splitting inside quoted strings.
    decoder = json.JSONDecoder()
    live, docs = {}, set()
    active = False
    with path.open(encoding='utf-8-sig') as f:
        for line, raw in enumerate(f, 1):
            raw = raw.strip()
            if not raw:
                continue
            h, end = decoder.raw_decode(raw)
            if raw[end:end+2] != '||' or not raw.endswith('|'):
                raise ValueError(f'{path.name}:{line} 记录分隔符错误')
            body = json.loads(raw[end+2:-1])
            kind = h['type']
            if kind == 'DOCHEAD':
                active = body['docType'] == 'PCB'
                if active:
                    docs.add(body['uuid'])
                    client = body.get('client','')
                continue
            if not active:
                continue
            if kind == 'DELETE_DOC':
                raise ValueError('包含删除标记，请导出最新 PCB')
            if kind not in ('COMPONENT','ATTR','PAD_NET','PAD'):
                continue
            key = (kind,h['id'])
            order = (-int(h.get('ticket',0)),client,-line)
            if key not in live or order < live[key][0]:
                live[key] = (order,body,line)
    if len(docs) != 1:
        raise ValueError(f'{path.name} 需要一个 PCB 文档')
    return {k:(v,n) for k,(_,v,n) in live.items() if v}


def extract(path):
    atoms = records(Path(path))
    refs, pins = {}, defaultdict(dict)
    for (kind,uid),(a,ln) in atoms.items():
        if kind == 'ATTR' and a.get('key') in ('Designator','位号'):
            parent = a['parentId']
            if ('COMPONENT',parent) in atoms:
                refs[parent] = a['value']
    for (kind,uid),(a,ln) in atoms.items():
        if kind == 'PAD_NET':
            tag,part,num,_ = json.loads(uid)
            if tag != 'PAD_NET' or part not in refs:
                continue
            ref,net = refs[part],a.get('padNet')
        elif kind == 'PAD' and '.' in str(a.get('num','')):
            ref,num = a['num'].rsplit('.',1)
            net = a.get('netName')
        else:
            continue
        if not str(num).isdigit() or not ref:
            continue
        pin = int(num)
        if pin in pins[ref]:
            raise ValueError(f'{ref}.{pin} 重复，无法确定焊盘')
        pins[ref][pin] = dict(net=net or '',line=ln,source=Path(path).name)
    if not pins:
        raise ValueError('未找到具备位号及数字针号的接口')
    return dict(pins)
