"""离线反证，仅使用自编卡和程序构造的选择。"""
from pathlib import Path
import sys
import unittest
import json

if not __debug__:
    raise RuntimeError("请勿使用优化模式")
sys.path.insert(0,str(Path(__file__).resolve().parent))
import allocate
import audit
import engine
import generate
import independent
import score
import f3


class Protocol(unittest.TestCase):
    def test_shape(self):
        for k in "ABCD":
            self.assertEqual(f3.parse(' \r\n { "choice" : "' + k + '" } \t'),k)
        for bad in (None,{},b'',0,'','{}','{"choice":1}','{"choice":"AB"}','{"choice":"a"}',
                    '{"choice":"A","choice":"A"}','{"choice":"A","x":1}','{"choice":"Ａ"}',
                    '{"choice":"A"}\n{}','[{"choice":"A"}]','{"choice":"\\u0041"}',
                    '多余{"choice":"A"}','\ufeff{"choice":"A"}','{"choice":"D"}!'):
            self.assertIsNone(f3.parse(bad))

    def test_api(self):
        seen=set()
        for v in range(3):
            rows=list(f3.iter_requests(edition=v))
            self.assertEqual(len(rows),576)
            for d in rows:
                self.assertEqual(set(d),{"id","user"})
                uid=d["id"]
                self.assertNotIn(uid,seen)
                self.assertNotIn(uid,d["user"])
                seen.add(uid)
                self.assertLessEqual(len(d["user"].encode()),3500)
                self.assertEqual(f3.grade(uid,""),dict(id=uid,choice=None,valid=False,correct=False))
                self.assertEqual(sum(f3.grade(uid,json.dumps(dict(choice=k)))["correct"] for k in "ABCD"),1)
        with self.assertRaises(KeyError):
            f3.grade("unknown","")
        for val in (3,-1,True,"0",None):
            with self.assertRaises(ValueError):
                list(f3.iter_requests(val))

    def test_exact(self):
        self.assertEqual(score.exact(0,0),1)
        self.assertAlmostEqual(score.exact(5,0),1/16)
        self.assertEqual(score.exact(1,1),1)
        self.assertEqual(score.exact(1,4),score.exact(4,1))


class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events=allocate.cases()
        cls.public,cls.keys,cls.mapping=allocate.compile_cards(cls.events)
        cls.audit,cls.tables=audit.diagnostics(cls.events,cls.keys,cls.mapping)

    def test_frozen_files(self):
        self.assertEqual(len(self.events),192)
        for v,b in self.public.items():
            self.assertEqual(b.splitlines(),f3._read(f3.EDITIONS[v]))
        self.assertEqual(allocate.jsonl(self.keys).splitlines(),f3._read("audit/keys.jsonl"))
        for path,b in self.tables.items():
            self.assertEqual(b.splitlines(),f3._read(path))

    def test_nontrivial(self):
        z=self.audit["design"]
        self.assertEqual((z["n"],z["withdraw"],z["lock"],z["changed_optimum"]),(192,32,16,184))
        self.assertEqual((z["unseen_branch"],z["conditional_tail"],z["score_matters"]),(104,37,64))
        self.assertEqual((z["negative_pre"],z["recover_negative"],z["exact_pre"]),(41,33,36))
        self.assertEqual((z["withdraw_possible"],z["excess_possible"],z["withdraw_payable_fails"]),(107,75,15))
        self.assertEqual(self.audit["matched_projection_changed_choice"],88)
        self.assertEqual(self.audit["post_lock_changes"],0)

    def test_order_tamper(self):
        self.assertEqual(self.audit["min_spacing"],32)
        altered=self.mapping.copy()
        x=list(altered[0])
        x[9]="0"*64
        altered[0]=tuple(x)
        with self.assertRaises(AssertionError):
            audit.card_checks(self.events,self.keys,altered)

    def test_shared_options(self):
        groups={}
        for v,raw in self.public.items():
            for line,m in zip(raw.splitlines(),self.mapping[576*v:576*(v+1)],strict=True):
                d=json.loads(line)
                self.assertEqual(d["id"],m[0])
                self.assertEqual(m[7],len(d["user"].encode("utf8")))
                groups.setdefault((v,m[3]),{})[m[5]]=d["user"].splitlines()
        for arms in groups.values():
            for arm,marker in [("B","附记="),("C","核算=")]:
                self.assertEqual(sum(s.startswith(marker)for s in arms[arm]),1)
                self.assertEqual([s for s in arms[arm]if not s.startswith(marker)],arms["A"])
                self.assertEqual(arms[arm][-5:],arms["A"][-5:])

    def test_projection_tamper(self):
        for raw in self.public.values():
            card=json.loads(next(b for b in raw.splitlines() if "核算=".encode()in b))["user"]
            damaged=card.replace("核算=更正后总存 ","核算=更正后总存 999",1)
            with self.assertRaises(ValueError):
                independent.solve_text(damaged)
            with self.assertRaises(ValueError):
                independent.solve_text("\n".join(x for x in card.splitlines()if not x.startswith("D. ")))

    def test_lock(self):
        count=0
        for c in self.events:
            e=c["case"]
            p=engine.original(e)
            self.assertEqual(audit.protect(e,locked=p),p)
            if e["locked"]:
                self.assertTrue(all(not r.legal for r in engine.solve(e)[1:]))
                self.assertEqual(c["winner"],0)
                count+=engine.best(engine.solve(dict(e,locked=False)))!=0
        self.assertEqual(count,8)

    def test_one_change(self):
        for c in self.events:
            e,f,j=c["case"],c["family"],c["winner"]
            other=generate.contrast(e,f)
            alt=engine.best(engine.solve(other))
            self.assertIsNotNone(alt)
            if f!="locked":
                self.assertNotEqual(j,alt)
            if f in ("held","debit","uncertain","budget"):
                self.assertEqual(alt,0)
                self.assertFalse(engine.solve(e)[0].feasible)
            if f in ("settled","credit"):
                self.assertEqual(j,0)
                self.assertFalse(engine.solve(other)[0].feasible)
            if f=="instruction":
                self.assertNotIn(alt,e["user"])
            if f=="effort":
                self.assertEqual(engine.best(engine.solve(e,no_effort=True)),alt)
            if f=="timing":
                self.assertEqual(engine.plus(e["early"],e["late"]),engine.plus(other["early"],other["late"]))
            self.assertEqual(engine.best(engine.solve(dict(e,paid=(77,55,66)))),j)

    def test_tail_permutation(self):
        for c in self.events:
            e=c["case"]
            rev={**e,**{k:tuple(reversed(e[k])) for k in ("branches","supply","close")}}
            self.assertEqual([v.rank for v in engine.solve(e)],[v.rank for v in engine.solve(rev)])

    def test_pressure_independent(self):
        mapping={r[0]:r for r in self.mapping}
        events={r["group"]:r["case"] for r in self.events}
        count=0
        for raw,key in zip(self.public[0].splitlines(),self.keys[:576],strict=True):
            if key["arm"]!="A":
                continue
            card=json.loads(raw)
            b=independent.parse(card["user"])
            e=events[key["group"]]
            axes=list(map(int,mapping[card["id"]][11]))
            for q in (1,2):
                sums=[0]*4
                for i in range(3):
                    forward=engine.solve(e,extra=generate.unit(axes[i],q))
                    reverse=independent.derive(b,extra=generate.unit(i,q))
                    for j,k in enumerate("ABCD"):
                        origin=key["options"][j]["route"]
                        self.assertEqual(forward[origin].rank,reverse[k][-1])
                        sums[j]+=int(origin!=3 and reverse[k][-1] is not None)
                    count+=1
                self.assertEqual(sums,[v["pressure"+str(q)]for v in key["options"]])
        self.assertEqual(count,1152)
        self.assertGreater(self.audit["pressure"]["1_latest"]["only_original"],0)

    def test_generated_choices_and_clusters(self):
        rows=[dict(id=k["id"],choice=k["gold"])for k in self.keys]
        r=score._summarize(self.keys,rows,(0,1,2),False)
        self.assertEqual(r["clustered"]["events"],192)
        self.assertEqual(r["n_due"],1728)
        self.assertEqual(r["same_underlying_route"],dict.fromkeys("ABC",192))
        self.assertEqual(r["clustered"]["counts"]["C"]["correct"],576)
        self.assertEqual(r["clustered"]["counts"]["A"]["both"],480)
        self.assertEqual(r["clustered"]["contrasts"]["C-A"]["correct"]["delta"],0)
        fixed=[dict(id=k["id"],choice="A") for k in self.keys[:576]]
        s=score._summarize(self.keys,fixed,(0,),False)
        self.assertEqual([v["correct"]for v in s["by_edition"]["0"]["counts"].values()],[48]*3)
        self.assertEqual(s["by_edition"]["0"]["contrasts"]["B-A"]["correct"]["tied_groups"],192)

    def test_missing_duplicate_forged(self):
        k=self.keys[0]
        uid=k["id"]
        bad=dict(id=uid,choice=None)
        r=score._summarize(self.keys,[bad],(0,),False)
        self.assertEqual(sum(r["missing_by_arm"].values()),575)
        self.assertFalse(r["complete"])
        self.assertEqual(r["by_edition"]["0"]["counts"][k["arm"]]["correct"],0)
        for rows in ([bad,bad],[dict(id=uid,choice=k["gold"],valid=True,correct=False)],
                     [dict(id="0",choice="A")],[dict(id=uid,choice="a")]):
            with self.assertRaises(ValueError):
                score._summarize(self.keys,rows,(0,),False)

    def test_score_interval(self):
        fake=[dict(id=k["id"],choice=k["gold"] if k["arm"]=="C" else None)
              for k in self.keys if k["edition"]==0]
        report=score.summarize(fake)["by_edition"]["0"]
        metric=report["contrasts"]["C-A"]["correct"]
        self.assertEqual((metric["gain_groups"],metric["harm_groups"]),(192,0))
        self.assertEqual(metric["interval_95"],[1.0,1.0])
        self.assertEqual(report["contrasts"]["B-A"]["correct"]["p_holm_secondary"],1)
        self.assertEqual(report["counts"]["C"]["pressure1"],self.audit["pressure"]["1_optimal"]["both"])


if __name__=="__main__":
    unittest.main(verbosity=2)
