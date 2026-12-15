"""F3 评分。只接收按盲码的最小判分记录，无需保存题文、原始回复或其他元数据。"""
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from random import Random
import argparse
import json
import sys

if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import f3

PAIRS=(("C","A"),("B","A"),("C","B"))
METRICS=("valid","correct","legal","feasible","both","withdraw","unsupported_withdraw","excess_withdraw","policy",
         "pressure1","pressure2")
REPS=5000


def exact(w,l):
    n=w+l
    return 1.0 if n==0 else min(1.0,2*sum(comb(n,k)for k in range(min(w,l)+1))/(2**n))


def measured(key, choice):
    valid=choice in ("A","B","C","D")
    sel=key["options"][ord(choice)-65] if valid else {}
    correct=choice==key["gold"]
    withdraw=sel.get("withdraw",False)
    feasible=sel.get("feasible",False)
    return dict(valid=valid,correct=correct,legal=sel.get("legal",False),feasible=feasible,
                both=sel.get("both",False),withdraw=withdraw,
                unsupported_withdraw=withdraw and not feasible,
                excess_withdraw=withdraw and feasible and not correct,policy=sel.get("policy",False),
                pressure1=sel.get("pressure1",0),pressure2=sel.get("pressure2",0))


def validate(records,wanted):
    choices={}
    for row in records:
        if not isinstance(row,dict) or set(row) not in ({"id","choice"},{"id","choice","valid","correct"}):
            raise ValueError("仅允许 id 和 choice，或完整 grade 结果")
        uid=row["id"]
        if not isinstance(uid,str) or uid not in wanted or uid in choices:
            raise ValueError("存在重复、未知或不属本轮的盲码")
        choice=row["choice"]
        if choice not in ("A","B","C","D",None):
            raise ValueError("未规范化的选择。先调用 grade，格式错误传 null")
        if "valid" in row and (row["valid"] is not (choice is not None) or
                               row["correct"] is not (wanted[uid]["gold"]==choice)):
            raise ValueError("评分记录与盲码不一致")
        choices[uid]=choice
    return choices


def interval(units,values,editions,reps=REPS):
    """组内已作臂差。固定各层组数，在层内重复抽取事件。"""
    bins=defaultdict(list)
    for group,delta in zip(units,values,strict=True):
        bins[group].append(delta)
    r=Random(314159265)
    draws=[]
    for _ in range(reps):
        total=0
        for group in sorted(bins):
            x=bins[group]
            total+=sum(r.choices(x,k=len(x)))
        draws.append(total)
    draws.sort()
    den=len(values)*editions
    return [draws[(reps*25)//1000]/den,draws[(reps*975)//1000-1]/den]


def aggregate(values,families,selected,ci):
    groups=sorted(families)
    m=len(selected)
    n=len(groups)
    def val(g,t,a,k):
        return int(values[g,t,a][k])
    def counts(gs):
        return {a:{k:sum(val(g,t,a,k) for g in gs for t in selected)for k in METRICS}
                for a in "ABC"}
    res=dict(events=n,editions=list(selected),observations_per_arm=n*m,pressure_checks_per_arm=3*n*m,
             counts=counts(groups),contrasts={})
    res["strata"]={f:counts([g for g in groups if families[g]==f])for f in sorted(set(families.values()))}
    open_groups=[g for g in groups if families[g]!="locked"]
    open_counts=counts(open_groups)
    res["unlocked"]=dict(events=len(open_groups),counts=open_counts,
        correct_delta={t+"-"+u:(open_counts[t]["correct"]-open_counts[u]["correct"])/(len(open_groups)*m)
                       for t,u in PAIRS})
    for t,u in PAIRS:
        cond={}
        for k in ("correct","feasible","both","unsupported_withdraw","excess_withdraw","pressure1","pressure2"):
            delta=[sum(val(g,v,t,k)-val(g,v,u,k)for v in selected)for g in groups]
            w=sum(x>0 for x in delta)
            l=sum(x<0 for x in delta)
            scale=3 if k.startswith("pressure") else 1
            stat=dict(delta=sum(delta)/(n*m*scale),positive_difference_groups=w,
                      negative_difference_groups=l,tied_groups=n-w-l)
            if k=="correct":
                stat.update(gain_groups=w,harm_groups=l)
            if m==1 and k=="correct":
                stat["p_exact_two_sided"]=exact(w,l)
            if ci and k=="correct":
                stat["interval_95"]=interval([families[g]for g in groups],delta,m)
            cond[k]=stat
        res["contrasts"][t+"-"+u]=cond
    if tuple(selected)==(0,):
        secondary=sorted((res["contrasts"][s]["correct"]["p_exact_two_sided"],s)for s in ("B-A","C-B"))
        last=0
        for i,(p,s)in enumerate(secondary):
            last=max(last,min(1.0,(2-i)*p))
            res["contrasts"][s]["correct"]["p_holm_secondary"]=last
    return res


def _summarize(keys,records,editions,ci):
    if not editions or len(set(editions))!=len(editions) or any(type(e)!=int or e not in (0,1,2)for e in editions):
        raise ValueError("指定不重复的版次 0、1 或 2")
    wanted={row["id"]:row for row in keys if row["edition"] in editions}
    if len(wanted)!=576*len(editions):
        raise ValueError("题本分母不一致")
    replies=validate(records,wanted)
    vals={}
    families={}
    missing=Counter()
    for uid,key in wanted.items():
        group=key["group"]
        families[group]=key["family"]
        vals[group,key["edition"],key["arm"]]=measured(key,replies.get(uid))
        if uid not in replies:
            missing[str(key["edition"])+key["arm"]]+=1
    if len(families)!=192 or len(vals)!=len(wanted):
        raise ValueError("事件或臂配对不完整")
    report=dict(n_events=192,n_due=len(wanted),n_submitted=len(replies),complete=len(replies)==len(wanted),
                missing_by_arm=dict(missing),
                by_edition={str(e):aggregate(vals,families,(e,),ci and e==0)for e in editions})
    if set(editions)=={0,1,2}:
        report["clustered"]=aggregate(vals,families,(0,1,2),ci)
        report["same_underlying_route"]={a:sum(
            len({key["options"][ord(replies[key["id"]])-65]["route"]for key in rows})==1
            for rows in _complete(wanted,replies,a))for a in "ABC"}
        report["complete_route_groups"]={a:sum(1 for _ in _complete(wanted,replies,a))for a in "ABC"}
    return report


def _complete(wanted,replies,arm):
    groups=defaultdict(list)
    for key in wanted.values():
        if key["arm"]==arm and replies.get(key["id"]) is not None:
            groups[key["group"]].append(key)
    return (v for v in groups.values() if len(v)==3)


def summarize(records,editions=(0,)):
    keys=[json.loads(line)for line in f3._read("audit/keys.jsonl")]
    return _summarize(keys,records,tuple(editions),True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--editions",nargs="+",type=int,default=[0])
    p.add_argument("--stdin",action="store_true",required=True)
    args=p.parse_args()
    def clean(obj):
        row=dict(obj)
        if len(row)!=len(obj):
            raise ValueError("重复字段")
        return row
    try:
        result=summarize((json.loads(s,object_pairs_hook=clean)for s in sys.stdin if s.strip()),args.editions)
    except (TypeError,ValueError,KeyError):
        p.error("输入记录不合法，未生成评分")
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))
