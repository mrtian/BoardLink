import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from boardlink import options
from engine import check, diff, load, order
from eda import extract, pcb_path

BASE=Path(__file__).resolve().parents[1]
def case(key):
    return load(BASE/'examples'/(key+'.json'))

def run(key):
    return check(*case(key))


class Harness(unittest.TestCase):
    def test_straight_manual_pin_table(self):
        report=run('straight')
        gold=['VCC','SDA','SCL','CLK','RESET','GND']
        self.assertEqual(report['counts'],{'ok':6})
        self.assertEqual([(r['a']['net'],r['b']['net'],r['b']['pin']) for r in report['rows']],
                         [(net,net,i+1) for i,net in enumerate(gold)])

    def test_reverse_and_resolve(self):
        spec,b=case('reverse')
        rows=check(spec,b)['rows']
        self.assertEqual([r['b']['pin'] for r in rows],[6,5,4,3,2,1])
        self.assertEqual([r['a']['pin'] for r in rows if r['reason']=='电源与地错接'],[1,6])
        self.assertEqual(sum(r['state']=='fail' for r in rows),6)
        self.assertEqual(options(spec,b)['F01']['same'],run('straight')['rows'])

    def test_assembly_parity(self):
        s,b=case('straight')
        for key,alt in [('a1','right'),('b1','right'),('aView','back'),('bView','back')]:
            c=dict(s['cables'][0],**{key:alt})
            self.assertEqual(order(c,6)[0],[6,5,4,3,2,1])
            self.assertEqual(order(dict(c,contacts='opposite'),6)[0],[1,2,3,4,5,6])

    def test_revision_and_custom(self):
        s,b=case('revision')
        old,new=run('baseline'),check(s,b)
        self.assertEqual(new['counts'],{'ok':8,'fail':2})
        self.assertEqual([(d['cable'],d['pin']) for d in diff(old,new)],[('F01',2),('F01',3)])
        self.assertEqual(new['rows'][6:],old['rows'][6:])
        custom=options(s,b)['F01']['custom']
        self.assertEqual([r['b']['pin'] for r in custom[:6]],[1,3,2,4,5,6])
        self.assertTrue(all(r['state']=='ok' for r in custom))

    def test_unknown(self):
        s,b=case('missing')
        self.assertEqual(check(s,b)['counts'],{'unknown':6})
        s['cables'][0]['b1']='left'
        self.assertEqual(check(s,b)['counts'],{'ok':6})

    def test_voltage(self):
        s,b=case('straight')
        s['rules']['VDD']['v']=[1.7,1.9]
        self.assertIn('电压不兼容',check(s,b)['rows'][0]['reason'])
        del s['rules']['VDD']['v']
        self.assertEqual(check(s,b)['rows'][0]['state'],'unknown')

    def test_wire_open_and_collision(self):
        s,b=case('baseline')
        wire=s['cables'][1]
        wire['map']=[1,2,3,0]
        self.assertEqual(check(s,b)['rows'][-1]['reason'],'必要连接断开')
        wire['map']=[1,2,3,3]
        with self.assertRaises(ValueError):
            check(s,b)
        del wire['map']
        self.assertEqual(check(s,b)['counts']['unknown'],4)

    def test_output_collision(self):
        s,b=case('straight')
        s['rules']['CLK-']['io']='out'
        self.assertEqual(check(s,b)['rows'][3]['reason'],'两端均为输出')

    def test_missing_rules(self):
        s,b=case('straight')
        del s['rules']['CLK-']
        self.assertEqual(check(s,b)['counts']['unknown'],1)

    def test_ambiguous_designator(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=(BASE/'examples/Main.epcb2').read_text()
            file=Path(tmp)/'input.epcb2'
            file.write_text(data.replace('"J2.1"','"J1.1"'))
            with self.assertRaises(ValueError):
                extract(file)

    def test_eprj3_instance_and_log(self):
        # Minimal parser unit fixture, not a complete editor project.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            idx=root/'Test.eprj3'
            idx.touch()
            (root/'pcb').mkdir()
            p=root/'pcb'/'Base.epcb2'
            def row(t,i,v,ticket=1):
                return json.dumps(dict(type=t,id=i,ticket=ticket))+'||'+json.dumps(v)+'|\n'
            key=json.dumps(['PAD_NET','u1','1','p1'])
            data=(row('DOCHEAD','',dict(docType='PCB',uuid='1'))+
                  row('COMPONENT','u1',dict(x=50))+
                  row('ATTR','a',dict(key='Designator',parentId='u1',value='J10'))+
                  row('PAD_NET',key,dict(padNet='CLK'),3)+
                  row('PAD_NET',key,dict(padNet='OLD'),2))
            p.write_text(data)
            self.assertEqual(extract(pcb_path(idx))['J10'][1]['net'],'CLK')
            p.write_text(data+row('PAD_NET',key,'',4))
            with self.assertRaises(ValueError):
                extract(p)
            (root/'pcb'/'Other.epcb2').touch()
            with self.assertRaises(ValueError):
                pcb_path(idx)
            self.assertEqual(pcb_path(idx,'Base'),p)

    def test_exit_codes(self):
        for key,rc in [('straight',0),('reverse',1),('missing',2),('absent',3)]:
            r=subprocess.run([sys.executable,'-B','boardlink.py','examples/'+key+'.json'],
                             cwd=BASE,capture_output=True)
            self.assertEqual(r.returncode,rc)
