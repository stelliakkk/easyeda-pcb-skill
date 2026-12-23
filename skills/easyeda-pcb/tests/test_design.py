"""Offline regression tests. Synthetic evidence is confined to a temporary directory."""
import contextlib
import copy
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check, connectivity, evidence, gerber_check, journal, rules, schem, snap


def fixture(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf8"))


def invoke(module, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            status = module.main(list(map(str, args)))
        except SystemExit as exc:
            status = exc.code
    return status, out.getvalue()


def build(typ, count=1, vin=5, **params):
    rails = [dict(name=n, v=v) for n,v in (("VIN",vin),("5V",5),("3V3",3.3),("VBUS",5))]
    return schem.build_netlist(dict(rails=rails,blocks=[dict(type=typ,count=count,params=params)]),
                               {"power_buck":"sy8089"} if typ=="power_buck" else {})


def codes(n):
    return {i["rule"] for i in schem.run_erc(n)}


class Circuits(unittest.TestCase):
    def test_bad_legacy(self):
        self.assertTrue({"SCH-RELAY-FLYBACK","SCH-LED-RES","SCH-USB-CC","SCH-TVX-VRWM"}<=codes(fixture("netlist.bad.json")))

    def test_empty(self):
        self.assertIn("SCH-EMPTY",codes(dict(parts=[],nets={})))

    def test_buck(self):
        n=build("power_buck",rail="3V3")
        self.assertNotIn("SCH-FB",codes(n))
        self.assertEqual(n["parts"][-2]["value"],45000)
        n["parts"][-2]["value"]="10k"
        self.assertIn("SCH-FB",codes(n))

    def test_input(self):
        self.assertIn("SCH-VIN",codes(build("power_buck",rail="3V3",vin=12)))

    def test_bus(self):
        for typ in ("rs485","can"):
            for term in (False,True):
                n=build(typ,term=term)
                self.assertNotIn("SCH-"+typ.upper()+"-TERM",codes(n))
            self.assertIn("SCH-BUS-ROLE",codes(build(typ)))

    def test_parallel(self):
        for typ in ("rs485","can","usb_typec_ufp","uart_port"):
            n=build(typ,count=2)
            groups={}
            for p in n["parts"]:
                groups.setdefault(p["instance"],set()).update(p["pins"].values())
            self.assertFalse(set.intersection(*groups.values())-{"3V3","5V","GND"})

    def test_bias(self):
        self.assertIn("SCH-RS485-BIAS",codes(build("rs485",term=True,bias=True,bias_ohm=680)))
        self.assertNotIn("SCH-RS485-BIAS",codes(build("rs485",term=True,bias=True,bias_ohm=330)))

    def test_cc(self):
        n=build("usb_typec_ufp")
        self.assertNotIn("SCH-USB-CC",codes(n))
        pins=n["parts"][0]["pins"]
        pins["CC2"]=pins["CC1"]
        n["parts"].pop(2)
        self.assertIn("SCH-USB-CC",codes(n))

    def test_flyback(self):
        n=build("relay_drive")
        self.assertNotIn("SCH-RELAY-FLYBACK",codes(n))
        d=next(p["pins"] for p in n["parts"] if p["kind"]=="D")
        d["A"],d["K"]=d["K"],d["A"]
        self.assertIn("SCH-RELAY-FLYBACK",codes(n))

    def test_driver(self):
        n=fixture("v2.netlist.json")
        for p in n["parts"]: p["pin_types"]={"1":"output","2":"dnc"}
        self.assertTrue({"SCH-DRIVERS","SCH-DNC"}<=codes(n))
        n["parts"][0].update(pin_types={"1":"input"},pin_limits={"1":{"abs_max":3.6}})
        n["parts"][1]["pin_limits"]={"1":{"vmax":5}}
        self.assertIn("SCH-LEVEL",codes(n))

    def test_resistor_units(self):
        for value,want in (("10m",0.01),("1M",1e6),("4K7",4700),("R01",0.01)):
            self.assertAlmostEqual(schem.parse_r(value),want)

    def test_pin_mapping(self):
        n=fixture("v2.netlist.json")
        n["parts"][0]["pin_no"]={"1":"1","2":"1"}
        self.assertIn("SCH-PIN-MAP",codes(n))


    def test_pin_arrays(self):
        for pins in (["1","2"],[],[None],None,"  ",["1",""]):
            n=fixture("v2.netlist.json")
            n["parts"][0]["pin_no"]={"1":pins,"2":"2"}
            self.assertIn("SCH-PIN-MAP",codes(n))
        n["parts"][0]["pin_no"]={"1":[1,3],"2":"2"}
        self.assertNotIn("SCH-PIN-MAP",codes(n))

    def test_missing_parameters(self):
        n=fixture("v2.netlist.json")
        del n["parts"][0]["value"]
        self.assertIn("SCH-INCOMPLETE",codes(n))
        n["rails"]=[dict(name="A",v=5)]
        n["nets"]["A"]["voltage"]=12
        self.assertIn("SCH-RAIL",codes(n))

    def test_bind(self):
        for key in ("mismatch","pin_conflicts","not_in_readback"):
            n=fixture("v2.netlist.json")
            n["bind_status"]={key:["R1"]}
            self.assertIn("SCH-BIND",codes(n))


class Calculators(unittest.TestCase):
    def test_ldo(self):
        self.assertNotEqual(invoke(schem,"calc","ldo","--vin",3.3,"--vout",5)[0],0)
        rc,out=invoke(schem,"calc","ldo","--vin",3.5,"--vout",3.3,"--dropout",0.4,"--json")
        self.assertEqual(json.loads(out)["verdict"],"DROPOUT")
        self.assertNotEqual(rc,0)

    def test_iq(self):
        rc,out=invoke(schem,"calc","ldo","--vin",5,"--vout",3,"--iout",0.1,"--iq",0.01,"--json")
        self.assertAlmostEqual(json.loads(out)["pd_w"],0.25)

    def test_bias(self):
        r=json.loads(invoke(schem,"calc","rs485-bias","--json")[1])
        self.assertEqual(r["input"]["rt_ohm"],60)
        self.assertLessEqual(r["recommend_ohm"],366)

    def test_copper(self):
        def estimate(oz,temp,layer="outer"):
            return json.loads(invoke(rules,"width","--current",2,"--delta-t",temp,"--copper",oz,
                                     "--length-mm",25,"--layer",layer,"--json")[1])
        a,b=estimate("0.5oz",5),estimate("1oz",5)
        self.assertGreater(a["width_mm"],b["width_mm"]*1.99)
        self.assertGreater(b["width_mm"],estimate("1oz",10)["width_mm"])
        self.assertGreater(estimate("1oz",5,"inner")["width_mm"],b["width_mm"])
        self.assertAlmostEqual(a["loss_w"],2*a["drop_v"])

    def test_via(self):
        for drill in (8,12,23,32,33):
            rc,out=invoke(rules,"via","--thickness",1.6,"--drill",drill,"--json")
            if drill>32: self.assertNotEqual(rc,0)
            else: self.assertGreaterEqual(json.loads(out)["drill_mil"],drill)

    def test_insulation(self):
        rc,out=invoke(rules,"clearance","--voltage",800,"--json")
        self.assertEqual(rc,2)
        self.assertNotIn("air_gap_mm",json.loads(out))
        self.assertEqual(invoke(rules,"clearance","--voltage",800,"--gap",1,"--required-gap",2)[0],1)

    def test_diff(self):
        for kind in ("diff-microstrip","diff-stripline"):
            a=["impedance","--type",kind,"--w",0.1,"--h",0.3,"--json"]
            self.assertEqual(invoke(rules,*a)[0],2)
            self.assertGreater(json.loads(invoke(rules,*a,"--s",0.2)[1])["z_ohm"],0)

    def test_invalid(self):
        for v in ("nan","-1","0","inf"):
            self.assertNotEqual(invoke(rules,"width","--current",v)[0],0)


class Geometry(unittest.TestCase):
    def setUp(self):
        self.s=fixture("v2.snapshot.json")
        self.n=fixture("v2.netlist.json")
        self.a,self.b=self.s["traces"]

    def report(self):
        r=check.Report()
        check.check_board(self.s,check.load_constraints(),r)
        connectivity.review(self.s,self.n,r,check._seg_seg_dist)
        return {i["rule"] for i in r.items if i["severity"]!="INFO"}

    def test_ok(self):
        self.assertEqual(self.report(),set())

    def test_parallel(self):
        self.b.update(y1=456,y2=456)
        self.assertIn("FAB-SHORT",self.report())

    def test_perpendicular(self):
        self.b.update(x1=600,x2=600,y1=390,y2=445)
        self.assertIn("FAB-SHORT",self.report())

    def test_gap(self):
        self.b.update(x1=600,x2=600,y1=390,y2=438)
        self.assertIn("CU-GAP",self.report())
        self.assertNotIn("FAB-SHORT",self.report())

    def test_different_layers(self):
        self.b.update(x1=600,x2=600,y1=390,y2=480,layer=2)
        self.assertNotIn("FAB-SHORT",self.report())
        self.assertIn("CU-OPEN",self.report())

    def test_pad(self):
        self.s["components"][0]["pads"][0].update(shape="rect",w=200,h=40,rotation=90)
        self.assertIn("FAB-SHORT",self.report())

    def test_via(self):
        self.s["components"][1]["pads"][0]["layer"]=2
        self.assertIn("CU-OPEN",self.report())
        via=dict(id="v",layers=[1,2],x=980,y=450,hole=10,diameter=28,net="A")
        self.s["vias"]=[via]
        self.assertNotIn("CU-OPEN",self.report())
        via["y"]=550
        self.assertIn("FAB-SHORT",self.report())
        via["layers"]=[1]
        self.assertIn("CU-SHAPE",self.report())

    def test_hole_gap(self):
        self.s["vias"]=[dict(id=i,layers=[1,2],x=x,y=450,hole=10,diameter=28,net="A")
                        for i,x in enumerate((620,635))]
        self.assertIn("DFM-HOLE",self.report())

    def test_pour_void(self):
        area=dict(id="c",net="A",layer=1,points=[[300,400],[1100,400],[1100,610],[300,610]])
        self.s["pours"]=[area]
        self.assertIn("FAB-SHORT",self.report())
        area["voids"]=[[[350,510],[1050,510],[1050,590],[350,590]]]
        self.s["traces"].remove(self.a)
        self.assertFalse({"CU-OPEN","FAB-SHORT"} & self.report())

    def test_cutout(self):
        self.s["board"]["cutouts"]=[[[550,430],[600,430],[600,480],[550,480]]]
        self.assertIn("DFM-EDGE",self.report())

    def test_unsupported(self):
        self.s["arcs"]=[{"id":"arc"}]
        self.assertIn("CU-COVER",self.report())
        self.a["width"]=0
        self.assertIn("CU-SHAPE",self.report())

    def test_mismatch(self):
        self.n["parts"][0]["pins"]["1"]="C"
        self.assertIn("CU-NET",self.report())

    def test_snap(self):
        comp=self.s["components"][0]
        r=snap.norm_components([comp])[0]
        self.assertEqual(r["height_mm"],comp["height_mm"])
        self.assertEqual(r["pads"][0]["number"],"1")
        with self.assertRaises(ValueError): snap.norm_vias([dict(x=1)])


    def test_alias(self):
        p=self.n["parts"][0]
        p["pin_no"]={"1":["1","2"],"2":"2"}
        self.assertIn("CU-MAPPING",self.report())
        p["pin_no"]["1"]=[]
        self.s["components"][0]["pads"].pop(0)
        self.s["traces"].pop(0)
        self.assertIn("CU-MAPPING",self.report())

    def test_large_pad(self):
        self.s["components"][1]["pads"][0]["diameter"]=100
        self.a["x2"]=960
        self.assertEqual(self.report(),set())
        self.a["x2"]=940
        self.assertTrue({"CU-OPEN","RT-STUB-02"}<=self.report())

    def test_pour_end(self):
        self.a["x2"]=900
        p=dict(id="c",layer=1,net="A",points=[[850,425],[1000,425],[1000,475],[850,475]])
        self.s["pours"]=[p]
        self.assertEqual(self.report(),set())
        p["layer"]=2
        self.assertTrue({"CU-OPEN","RT-STUB-02"}<=self.report())

    def test_edge_process(self):
        board=self.s["board"]
        # The nearest copper is the left edge of R1 at 382.5 mil.
        for finish,limit in (("routed",0.20),("vcut",0.40)):
            board["edge_finish"]=finish
            for delta in (0,-0.001):
                left=382.5-(limit+delta)/0.0254
                board["outline"]=[[left,0],[1400,0],[1400,1000],[left,1000]]
                self.assertEqual("DFM-EDGE" in self.report(),delta<0)

    def test_copper_process(self):
        self.a["width"]=6
        self.assertNotIn("DFM-WIDTH",self.report())
        self.s["board"]["copper_oz"]=2
        self.assertIn("DFM-WIDTH",self.report())
        self.s["board"]["copper_oz"]=7
        self.assertIn("DFM-COPPER",self.report())

    def test_holes_coverage(self):
        del self.s["holes"]
        self.assertIn("CU-EXPORT",self.report())
        self.s["coverage"]["holes"]=False
        self.assertIn("CU-COVER",self.report())

    def test_npth(self):
        self.s["holes"]=[dict(x=700,y=450,hole=50,diameter=50,plated=False)]
        r=check.Report()
        connectivity.review(self.s,self.n,r,check._seg_seg_dist)
        self.assertIn(("DFM-NPTH","FAIL"),{(i["rule"],i["severity"]) for i in r.items})
        self.s["holes"]=[dict(x=700,y=450,keepout_mil=60)]
        self.assertIn("DFM-NPTH",self.report())

    def test_layer_conflict(self):
        self.a.update(layers=[1,2],plated=True)
        self.assertIn("CU-SHAPE",self.report())
        self.a.update(layers=[1],layer=2)
        self.assertIn("CU-SHAPE",self.report())

    def test_board_fields(self):
        self.s["board"]["thickness_mm"]=-1
        self.b["id"]=self.a["id"]
        self.assertTrue({"CU-BOARD","CU-ID"}<=self.report())
        del self.b["id"]
        self.assertIn("CU-ID",self.report())


class Workflow(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d=Path(folder.name)
        self.n=fixture("v2.netlist.json")
        self.s=fixture("v2.snapshot.json")

    def save(self,name,obj):
        path=self.d/name
        path.write_text(json.dumps(obj),encoding="utf8")
        return path

    def test_conflicting_export(self):
        t=self.s["traces"][0]
        t.update(layers=[1,2],plated=True)
        traces,_=snap.norm_lines([t])
        self.assertEqual(traces[0]["layers"],[1,2])
        with self.assertRaises(ValueError):
            connectivity.make(traces[0],"trace","test",[1,2])

    def test_roundtrip(self):
        opts=[]
        s=copy.deepcopy(self.s)
        board=s["board"]
        for arg,key in (("components","components"),("lines","traces"),("vias","vias")):
            opts+=["--"+arg,self.save(arg,{"value":s.pop(key)})]
        target=self.d/"snap.json"
        rc,_=invoke(snap,*opts,"--outline",self.save("outline",dict(points=board.pop("outline"))),
                    "--extra",self.save("meta",s),"--copper",2,"--thickness",1.6,"-o",target)
        self.assertEqual(rc,0)
        self.assertEqual(invoke(check,target,"--netlist",self.save("n",self.n),"--gate")[0],2)
        self.assertEqual(json.loads(invoke(check,target,"--netlist",self.d/"n","--json")[1])["verdict"],"PASS")

    def test_gate(self):
        s,n=self.save("s",self.s),self.save("n",self.n)
        opts=[s,"--netlist",n,"--gate","--json"]
        self.assertEqual(invoke(check,*opts)[0],2)
        data=dict(revision=self.s["revision"],snapshot_sha256=evidence.digest(s),
                  netlist_sha256=evidence.digest(n),routing_changed=False,checks={})
        for k in evidence.REQUIRED:
            f=self.save(k,{"test":k})
            data["checks"][k]=dict(status="PASS",errors=0,unresolved_warnings=0,file=k,reviewer="unit-test",sha256=evidence.digest(f))
        for status,want in (("PASS",0),("REVIEW",3),("FAIL",1),("PASS",0)):
            data["checks"]["dfm"]["status"]=status
            rc,out=invoke(check,*opts,"--evidence",self.save("e",data))
            self.assertEqual(rc,want,out)
        native=data["checks"]["native_drc"]
        del native["unresolved_warnings"]
        self.assertEqual(invoke(check,*opts,"--evidence",self.save("e",data))[0],2)
        native["unresolved_warnings"]=1
        self.assertEqual(invoke(check,*opts,"--evidence",self.save("e",data))[0],3)
        native["unresolved_warnings"]=0
        self.save("e",data)
        self.save("copper",{"changed":True})
        self.assertEqual(invoke(check,*opts,"--evidence",self.d/"e")[0],2)
        self.n["parts"][0]["pins"]["1"]="B"
        self.save("n",self.n)
        self.assertEqual(invoke(check,*opts,"--evidence",self.d/"e")[0],1)

    def test_journal(self):
        j=fixture("journal.rounds.json")
        p=ROOT/"examples"
        final,_=journal.load_segs(p/"eda-export.lines.after.json","test")
        self.assertTrue(any(i["rule"]=="RT-JRN-OK" for i in journal.reconcile(j,final)[0]))
        del final["VDD"]["301"]
        for i in journal.reconcile(j,final)[0]:
            self.assertNotEqual(i["rule"],"RT-JRN-OK")
        final["GND"]["201"][-1]=16
        self.assertIn("RT-JRN-CHANGE",{i["rule"] for i in journal.reconcile(j,final)[0]})

    def test_legacy_split(self):
        j=fixture("journal.baseline.json")
        final,_=journal.load_segs(ROOT/"examples"/"eda-export.lines.split.json","test")
        items,stats=journal.reconcile(j,final)
        self.assertEqual(stats["split"],3)
        self.assertIn("RT-JRN-OK",{i["rule"] for i in items})
        final["VDD"]["101"]=j["baseline"]["VDD"]["101"]
        self.assertIn("RT-JRN-06",{i["rule"] for i in journal.reconcile(j,final)[0]})

    def test_overlap(self):
        j=fixture("journal.rounds.json")
        final,_=journal.load_segs(ROOT/"examples"/"eda-export.lines.overlap.json","test")
        self.assertIn(("RT-JRN-05","FAIL"),{(i["rule"],i["severity"]) for i in journal.reconcile(j,final)[0]})

    def test_journal_wrong_net(self):
        j=fixture("journal.rounds.json")
        j["rounds"][0]["deleted"].append("201")
        final,_=journal.load_segs(ROOT/"examples"/"eda-export.lines.after.json","test")
        self.assertIn("RT-JRN-ID",{i["rule"] for i in journal.reconcile(j,final)[0]})

    def test_led_bulk_threshold(self):
        n=fixture("indicator/netlist.json")
        self.assertNotIn("SCH-PWR-BULK",codes(n))
        n["parts"][3]["value"]="9.99uF"
        self.assertIn("SCH-PWR-BULK",codes(n))

    def test_public_example(self):
        p=ROOT/"examples"/"indicator"
        for name,gate,status,verdict in (("board",[],0,"PASS"), ("board",["--gate"],2,"INCOMPLETE"),
                                        ("open",["--gate"],1,"BLOCKED")):
            rc,out=invoke(check,p/(name+".json"),"--netlist",p/"netlist.json","--json",*gate)
            result=json.loads(out)
            self.assertEqual((rc,result["verdict"]),(status,verdict))
            if name=="open":
                self.assertTrue(any(row["rule"]=="CU-OPEN" and row["where"]=="LED_A"
                                    for row in result["items"]))

    def test_legacy_decap(self):
        p=ROOT/"examples"
        for kind in ("bad","ok"):
            rc,out=invoke(check,p/f"snapshot.decap.{kind}.json","--netlist",p/"netlist.decap.json","--json")
            self.assertEqual(rc,0)
            self.assertEqual(json.loads(out)["verdict"], "BLOCKED" if kind=="bad" else "INCOMPLETE")
            self.assertEqual("BLK-DECAP" in {i["rule"] for i in json.loads(out)["items"] if i["severity"]=="FAIL"},kind=="bad")

    def test_unsafe_draft(self):
        for p in self.n["parts"]: p["lcsc"]="C1"
        path=self.d/"draft.js"
        for ids in ([],["1","2"]):
            self.n["parts"][0]["pin_no"]={"1":ids,"2":"2"}
            rc,_=invoke(schem,"playbook",self.save("n",self.n),"--project-uuid","P","--page-uuid","D","--js",path)
            self.assertNotEqual(rc,0)
            self.assertFalse(path.exists())

    def test_objects(self):
        self.assertTrue(list(journal.compare_extras({},{"vias:v":1},{})))
        self.assertFalse(list(journal.compare_extras({},{"vias:v":1},{"vias:v":"checked"})))

    def test_cam(self):
        p=self.save("m",dict(revision="r",copper_layers=2,files={}))
        self.assertEqual(gerber_check.inventory(p)["verdict"],"INCOMPLETE")
        files={}
        for key in ("copper_1","copper_2","outline","mask_top","mask_bottom","drill","netlist"):
            files[key]=key
            (self.d/key).write_text("METRIC\nT01\nM30" if key=="drill" else "%FSLAX24Y24*%\n%MOMM*%\nM02*")
        p=self.save("m",dict(revision="r",copper_layers=2,files=files))
        self.assertEqual(gerber_check.inventory(p)["verdict"],"INVENTORY_OK")

    @unittest.skipUnless(shutil.which("node"),"Node required for offline JS mock")
    def test_document_guard(self):
        for p in self.n["parts"]: p["lcsc"]="C1"
        path=self.d/"draft.js"
        rc,out=invoke(schem,"playbook",self.save("n",self.n),"--project-uuid","P","--page-uuid","D","--js",path)
        self.assertEqual(rc,0,out)
        code=path.read_text(encoding="utf8")
        self.assertNotIn("sch_Document.save(",code)
        mock="""const eda={lib_Device:{getByLcscIds(){throw Error('UNEXPECTED')}},dmt_SelectControl:{
            getCurrentDocumentInfo(){return {documentType:3,parentProjectUuid:'P',uuid:'D'}}}};\n"""
        ret=subprocess.run(["node","-"],input=mock+code,text=True,capture_output=True,encoding="utf8")
        self.assertNotEqual(ret.returncode,0)
        self.assertIn("工程或原理图页不一致",ret.stderr)


    @unittest.skipUnless(shutil.which("node"),"Node required for offline JS mock")
    def test_draft_flow(self):
        for p in self.n["parts"]: p["lcsc"]="C1"
        path=self.d/"draft.js"
        rc,_=invoke(schem,"playbook",self.save("n",self.n),"--project-uuid","P","--page-uuid","D","--js",path)
        self.assertEqual(rc,0)
        mock="""let calls=0, seq=0;
        const eda={
        lib_Device:{getByLcscIds(){return [{}]}},
        dmt_SelectControl:{getCurrentDocumentInfo(){return {documentType:1,parentProjectUuid:'P',
          uuid: ++calls >= LIMIT ? 'other':'D'}}},
        sch_PrimitiveComponent:{
          create(){console.log('placed mock');return {PrimitiveId:String(++seq)}},
          get(){return {OtherProperty:{}}},modify(){console.log('modify mock');return true},
          getAllPinsByPrimitiveId(){return [{PinNumber:'1',X:10,Y:10},{PinNumber:'2',X:10,Y:30}]}
        },sch_PrimitiveWire:{create(){console.log('wire mock');return true}}};
        """
        for limit in (3,100):
            ret=subprocess.run(["node","-"],input=mock.replace("LIMIT",str(limit))+path.read_text(encoding="utf8"),
                               text=True,capture_output=True,encoding="utf8")
            if limit==3:
                self.assertNotEqual(ret.returncode,0)
                self.assertEqual(ret.stdout.count("placed mock"),1)
                self.assertNotIn("modify mock",ret.stdout)
                self.assertNotIn("wire mock",ret.stdout)
            else:
                self.assertEqual(ret.returncode,0,ret.stderr)
                self.assertEqual(ret.stdout.count("wire mock"),4)


if __name__=="__main__":
    unittest.main()
