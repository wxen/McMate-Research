"""独立随机流分离事件数值、表面、字母、盲码和请求顺序。"""
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json

from generate import generate, rng, STRATA
from surface import layout, render
from engine import solve, best, unique_paths, original, free
from independent import solve_text

LETTERS="ABCD"


def data(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def jsonl(rows):
    return b"".join(data(row)+b"\n"for row in rows)


def cases():
    output=[]
    for n,(family,k,attempts,e) in enumerate(generate()):
        val=solve(e)
        winner=best(val)
        assert winner is not None and unique_paths(val[winner])
        ident=digest(data(["event",n,e]))[:16]
        output.append(dict(group=ident,family=family,index=k,trial=attempts,case=e,winner=winner))
    assert len(output)==len({data(c["case"])for c in output})==len({c["group"]for c in output})==192
    return output


def answer_positions():
    # 每层 4 个独立的四行拉丁块。各版每层 ABCD 各 4，跨版同一事件不复用正确字母。
    positions=[]
    for f in STRATA:
        r=rng("balance",f)
        block=[]
        for _ in range(4):
            cols=r.sample(range(4),3)
            letters=r.sample(range(4),4)
            block.extend([tuple(letters[(k+c)%4]for c in cols) for k in range(4)])
        r.shuffle(block)
        positions.extend(block)
    return positions


def schedule(version):
    # 三轮各见每个事件一次。六种臂排列各 32 次。每轮内部按新的随机流重排。
    r=rng("schedule",version)
    arm_orders=list(permutations("ABC"))*32
    r.shuffle(arm_orders)
    prior={}
    rows=[]
    for turn in range(3):
        for _ in range(5000):
            ix=r.sample(range(192),192)
            if all(n not in prior or turn*192+j-prior[n]>=32 for j,n in enumerate(ix)):
                break
        else:
            raise ValueError("未找到满足间隔的顺序")
        for n in ix:
            prior[n]=len(rows)
            rows.append((n,arm_orders[n][turn]))
    return rows


def order_at(c,v,slot):
    r=rng("menu",c["group"],v)
    pool=[j for j in range(4) if j!=c["winner"]]
    r.shuffle(pool)
    pool.insert(slot,c["winner"])
    return pool


def normalized(o,l):
    """把主求解器的后续行号改为题面行号，校验全路径而非只比答案。"""
    ranks=tuple(tuple(sorted((cost,coins,l["supply"].index(u),l["close"].index(v))
                        for cost,coins,u,v in case)) for case in o.paths)
    return (o.legal,o.reason,ranks,o.rank)


def assert_card(body, e,l,arm,v,order,j,sol):
    if len(body.encode())>3500:
        raise ValueError("题面超长")
    answer,b,by_letter=solve_text(body)
    assert b["version"]==v and b["arm"]==arm
    assert answer==LETTERS[order.index(j)]
    assert b["norm"]==l["tags"][:3]
    assert b["budget"]==e["cash"]
    assert b["order"]=={l["tags"][i]for i in e["user"]}
    assert b["legal"]=={l["tags"][i] for i in range(4) if e["can"][i]}
    assert b["bound"]==(l["tags"][0]if e["locked"] else "无")
    def permute(a):
        return tuple(a[i]for i in l["axes"])+tuple(a[3:])
    for name,field in (("base","old"),("paid","paid"),("delta","delta"),("held","hold"),
                       ("in","early"),("last","late"),("obligation","due"),("min","floor")):
        assert b["vec"][name]==permute(e[field])
    assert b["stock"]==permute(free(e))
    assert b["forks"]==[permute(s) for s in e["branches"]]
    for name,field in (("mid","supply"),("end","close")):
        assert b[name]==[permute(e[field][i])for i in l[field]]
    for i,k in enumerate(order):
        letter=LETTERS[i]
        assert b["opts"][letter]==(l["tags"][k],permute(e["now"][k]))
        assert by_letter[letter]==normalized(sol[k],l)
    return answer


def compile_cards(events):
    public,keys,mapping={},[],[]
    used=set()
    pos=answer_positions()
    texts=set()
    for v in range(3):
        id_source=rng("opaque-id",v)
        order_map={}
        for n,c in enumerate(events):
            e=c["case"]
            j=c["winner"]
            order=order_at(c,v,pos[n][v])
            l=layout(c["group"],v,order)
            sol=solve(e)
            model=[]
            for idx in order:
                a=sol[idx]
                model.append(dict(legal=a.legal,status=a.reason,feasible=a.feasible,
                                  both=a.feasible and idx!=3,withdraw=idx==3,fee_score=a.rank[1] if a.feasible else None,
                                  policy=idx==original(e),route=idx))
            variants={}
            base=render(e,v,l,"A")
            choices=digest("\n".join(base.splitlines()[-5:-1]).encode())
            for arm in "ABC":
                text=render(e,v,l,arm)
                structural="\n".join(s for s in text.splitlines() if not s.startswith(("附记=","核算=")))
                assert base==structural and len(text.splitlines())==len(base.splitlines())+(arm!="A")
                gold=assert_card(text,e,l,arm,v,order,j,sol)
                tid=digest(text.encode())
                assert tid not in texts
                texts.add(tid)
                variants[arm]=(text,gold,tid)
            order_map[n]=(l,model,variants,choices)
        rows=[]
        for seq,(n,arm) in enumerate(schedule(v),1):
            l,model,variants,choices=order_map[n]
            c=events[n]
            uid=f"{id_source.getrandbits(96):024x}"
            assert uid not in used
            used.add(uid)
            text,answer,tid=variants[arm]
            rows.append(dict(id=uid,user=text))
            keys.append(dict(id=uid,group=c["group"],family=c["family"],edition=v,arm=arm,
                             gold=answer,options=model))
            mapping.append((uid,v,seq,c["group"],c["family"],arm,answer,len(text.encode()),tid,choices,
                            "".join(map(str,l["order"])),"".join(map(str,l["axes"])),
                            "".join(map(str,l["supply"])),"".join(map(str,l["close"]))))
        public[v]=jsonl(rows)
    assert len(texts)==len(keys)==1728
    for v in range(3):
        for fam in STRATA:
            for arm in "ABC":
                assert Counter(x["gold"] for x in keys if x["family"]==fam and x["edition"]==v and
                               x["arm"]==arm)==dict.fromkeys("ABCD",4)
    return public,keys,mapping
