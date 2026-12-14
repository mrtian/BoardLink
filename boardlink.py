#!/usr/bin/env python3
"""BoardLink — GPL-3.0-only."""
import argparse, csv, json, sys, subprocess, copy
from pathlib import Path
from engine import load, check, diff, endpoints, judge
from eda import pcb_path,extract


def options(spec,boards):
    # Simulate one cable change at a time. Never write back to the PCB.
    result={}
    for i,c in enumerate(spec['cables']):
        variants={}
        if c['kind']=='ffc':
            for k in ('same','opposite'):
                other=copy.deepcopy(spec)
                other['cables'][i]['contacts']=k
                variants[k]=check(other,boards)['rows']
        # Only propose a permutation when every source has a unique, safe peer.
        a,b=[endpoints(spec,boards,c[k]) for k in ('a','b')]
        choices=[[y['pin'] for y in b if judge(x,y,'')[0]=='ok'] for x in a]
        if all(len(q)==1 for q in choices) and len(set(q[0] for q in choices))==len(a):
            other=copy.deepcopy(spec)
            other['cables'][i].update(kind='wire',map=[q[0] for q in choices])
            variants['custom']=check(other,boards)['rows']
        result[c['id']]=variants
    return result


def report(path, args):
    spec,boards=load(path)
    if args.eda:
        for data in spec['boards'].values():
            source=pcb_path(path.parent/data['file'],data.get('pcb'))
            proc=subprocess.run([args.eda,'format','validate','--file',str(source.resolve())],
                                capture_output=True,text=True,timeout=45)
            validation=json.loads(proc.stdout)
            if proc.returncode or not validation.get('ok') or not validation['value']['ok']:
                raise ValueError(source.name+' 官方 CLI 校验失败 '+proc.stdout[:250])
            print(source.name,validation['value']['summary'],file=sys.stderr)
    output=check(spec,boards)
    if args.before:
        output['changes']=diff(check(*load(args.before)),output)
    if args.html:
        template=Path(__file__).with_name('report.html').read_text(encoding='utf8')
        data=dict(report=output,options=options(spec,boards),cables=spec['cables'])
        payload=json.dumps(data,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
        args.html.write_text(template.replace('@@PAYLOAD@@',payload),encoding='utf8')
    if args.csv:
        def safe(v):
            s=str(v)
            return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s
        with args.csv.open('w',encoding='utf-8-sig',newline='') as fh:
            w=csv.writer(fh)
            w.writerow(['线束','起点','源针','源网络','终点','目标针','目标网络','结果','依据'])
            for r in output['rows']:
                a,b=r['a'],r['b'] or {}
                w.writerow(map(safe,[r['cable'],a['port'],a['pin'],a['net'],r['target'],
                                     b.get('pin',''),b.get('net',''),r['state'],r['reason']]))
    return output


def main():
    p=argparse.ArgumentParser(description='BoardLink · 逐针检查跨板连接')
    p.add_argument('file',type=Path)
    p.add_argument('--list',action='store_true',help='列出 PCB 中的接口与网络')
    p.add_argument('--eda',help='本机 LCEDA-Pro 可执行文件路径，先校验 PCB')
    for key in ['html','csv','before','json']:
        p.add_argument('--'+key,type=Path)
    args=p.parse_args()
    if args.list:
        print(json.dumps(extract(pcb_path(args.file)),ensure_ascii=False,indent=2))
        return 0
    # Block accidental replacement of project, configuration or program sources.
    for kind in ('html','csv','json'):
        dest=getattr(args,kind)
        if dest and (dest.suffix.lower()!='.'+kind or dest.is_symlink() or
                     dest.resolve() in (args.file.resolve(),Path(__file__).with_name('report.html').resolve(),
                                        args.before.resolve() if args.before else None)):
            raise ValueError('请选择独立的输出文件')
    out=report(args.file,args)
    if args.json:
        args.json.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(out['title'],out['counts'])
    for row in out['rows']:
        a,b=row['a'],row['b'] or {}
        print(row['cable'],a['port'],a['pin'],a['net'],'→',row['target'],
              b.get('pin','?'),b.get('net','?'),row['state'],row['reason'])
    if 'changes' in out:
        print('变更路径',[(v['cable'],v['pin']) for v in out['changes']])
    return 1 if 'fail' in out['counts'] else 2 if 'unknown' in out['counts'] else 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,subprocess.SubprocessError) as exc:
        print('输入或环境错误',exc,file=sys.stderr)
        sys.exit(3)
