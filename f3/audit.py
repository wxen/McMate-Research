"""仅用自编设计进行反事实、绑定、不可见压力和简单启发式诊断。"""
from collections import Counter,defaultdict
import csv
import io

from engine import free, margin, first, original, serve, solve, best, minus, plus, due_only
from generate import STRATA, contrast, unit

CN = dict(zip(STRATA,("临时减记","临时增记","他单专占","已结防重扣","到货时序","费用上限",
                     "额外代价","替代资格","明确指示","唯一可撤","绑定对照","未定到账")))


def table(header,rows):
    buf=io.StringIO(newline="")
    cols=header.split()
    w=csv.writer(buf,lineterminator="\n")
    w.writerow(cols)
    for row in rows:
        assert len(row)==len(cols)
        w.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def protect(e, floor=0, locked=None):
    if locked is not None:
        return locked
    d=original(e)
    def enough(j):
        return min(minus(margin(e),e["now"][j][:3]))>=floor
    if d is None or d==3 or enough(d):
        return d
    return next((j for j in range(3) if not first(e,j)[0] and enough(j)),d)


def policies(e,z,j):
    base=original(e)
    stale=dict(e,delta=(0,0,0))
    cheap=lambda i:sum(e["now"][i][3:])
    feasible_now=[i for i in range(3) if z[i].legal]
    fallback=next((i for i,o in enumerate(z[:3]) if o.feasible),base)
    return dict(original=base,stale=protect(stale),latest=protect(e),over=protect(e,1),
                cheapest=min(feasible_now,key=cheap),short=next((i for i in feasible_now if due_only(e,i)),base),
                reachable=fallback,optimal=j)


def status(sol,j):
    return "none" if j is None else sol[j].reason


def success(sol,j):
    return int(j is not None and serve(sol[j],j))


def card_checks(events,keys,assign):
    groups=defaultdict(list)
    gaps=[]
    sizes=defaultdict(list)
    abc=Counter()
    for row in assign:
        groups[row[3],row[1]].append(row)
        sizes[row[1],row[5]].append(row[7])
        abc[row[1],row[5],row[6]]+=1
    assert len(groups)==576 and set(abc.values())=={48}
    orders=Counter()
    for (g,v),s in groups.items():
        assert len(s)==3 and {r[5] for r in s}==set("ABC")
        assert len({(r[6],r[9],r[10],r[11],r[12],r[13]) for r in s})==1
        s=sorted(s,key=lambda r:r[2])
        orders[v,"".join(r[5]for r in s)]+=1
        gaps.extend([s[1][2]-s[0][2],s[2][2]-s[1][2]])
    assert min(gaps)>=32 and len(orders)==18 and set(orders.values())=={32}
    for c in events:
        assert len({groups[c["group"],v][0][6]for v in range(3)})==3
    assert len({k["id"]for k in keys})==1728
    return dict(min_spacing=min(gaps),counts=dict(events=192,arms=3,surfaces=3,blind_ids=1728,
        paired_triples=576,letters_per_arm_edition=48,order_permutation_count=32),
        sizes={str(v)+a:dict(min=min(b),max=max(b),mean=round(sum(b)/len(b),2))
               for (v,a),b in sorted(sizes.items())})


def diagnostics(events,keys,assign):
    checks=card_checks(events,keys,assign)
    counterfactual=[]
    pressure=[]
    policies_rows=[]
    locked=[]
    heuristics=[]
    row_summary=[]
    byfamily=defaultdict(Counter)
    totals=Counter()
    per_rule=defaultdict(Counter)
    stress=defaultdict(Counter)
    hidden_by_group={}
    same_projection=0
    ties=0
    for c in events:
        g,family,e,j=c["group"],c["family"],c["case"],c["winner"]
        z=solve(e)
        cf=contrast(e,family)
        cz=solve(cf)
        other=best(cz)
        same_projection+=int(other!=j and (plus(e["old"],e["delta"]),free(e),margin(e))==
                             (plus(cf["old"],cf["delta"]),free(cf),margin(cf)))
        ties+=int(sum(v.rank==z[j].rank for v in z)!=1)
        assert other is not None and (other!=j or family=="locked")
        if family!="locked":
            assert other!=j
        default=original(e)
        s=policies(e,z,j)
        assert default in (0,1,2)
        normal_feasible=sum(o.feasible for o in z[:3])
        if j==3:
            assert not normal_feasible and z[j].feasible and z[default].legal
        contingent=int(len(set(p[0][2:]for p in z[j].paths))>1)
        a=Counter(n=1,withdraw=int(j==3),lock=int(e["locked"]),changed_optimum=int(other!=j),
                  policy_ok=success(z,default),guard_ok=success(z,s["latest"]),
                  full_window_ok=success(z,s["reachable"]),both=int(j<3),
                  unseen_branch=int(len(e["branches"])==2),conditional_tail=contingent,
                  negative_pre=int(min(margin(e))<0),recover_negative=int(min(margin(e))<0 and j<3),
                  exact_pre=int(min(minus(margin(e),e["now"][j][:3]))==0 and j<3),
                  withdraw_possible=int(z[3].feasible),excess_possible=int(z[3].feasible and j!=3),
                  withdraw_payable_fails=int(z[3].legal and not z[3].feasible),
                  withdraw_denied=int(not z[3].legal),one_route=int(normal_feasible==1),
                  score_matters=int(normal_feasible>=2),first_legal=int(sum(o.legal for o in z)==1),
                  default_due=int(z[default].reason=="due"),default_close=int(z[default].reason=="close"))
        totals.update(a)
        byfamily[family].update(a)
        counterfactual.append((g,CN[family],j,other,int(j!=other),z[j].rank[1],cz[other].rank[1],
            status(z,other),status(cz,j),default,status(z,default),normal_feasible,
            status(z,3),len(e["branches"]),contingent,min(margin(e)),min(minus(margin(e),e["now"][j][:3])),
            sum(o.legal for o in z),sum(o.feasible for o in z)))
        for rule,pick in s.items():
            change=int(pick!=default)
            now=success(z,pick)
            prior=success(z,default)
            legal=int(pick is not None and z[pick].legal)
            ok=int(pick is not None and z[pick].feasible)
            charge=sum(e["now"][pick][:3]) if legal else None
            policies_rows.append((g,CN[family],rule,pick,status(z,pick),int(pick==j),legal,ok,now,change,
                                  charge,e["now"][pick][3]if legal else None,e["now"][pick][4]if legal else None))
            per_rule[rule].update(n=1,correct=int(pick==j),legal=legal,feasible=ok,both=now,changed=change,
                          gain=int(now>prior),harm=int(now<prior),unchanged_result=int(change and now==prior))
        # 同步后锁定是严格负控，旧快照先绑定另列。无法支付不改成替代。
        frozen=protect(e,locked=default)
        assert frozen==default
        old=original(dict(e,delta=(0,0,0)))
        locked.append((g,CN[family],int(e["locked"]),default,frozen,status(z,frozen),old,status(z,old),
                       success(z,old),int(old!=default),s["latest"],int(s["latest"]!=default)))
        if e["locked"]:
            assert s["latest"]==default==j==0
        h={1:[0]*4,2:[0]*4}
        for q in (1,2):
            for axis in range(3):
                shadow=solve(e,extra=unit(axis,q))
                for i in range(4):
                    h[q][i]+=success(shadow,i)
                result={k:success(shadow,s[k])for k in ("original","latest","reachable","optimal")}
                pressure.append((g,CN[family],axis,q,*(result.values()),*(int(o.feasible)for o in shadow)))
                for k in ("latest","reachable","optimal"):
                    base=result["original"]
                    now=result[k]
                    stress[q,k].update(n=1,base=base,both=now,only_original=int(base>now),
                                       only_rule=int(now>base),neither=int(base==now==0))
        hidden_by_group[g]=h
    for k in keys:
        for action in k["options"]:
            for q in (1,2):
                action["pressure"+str(q)]=hidden_by_group[k["group"]][q][action["route"]]
    for f in STRATA:
        r=byfamily[f]
        row_summary.append((CN[f],*(r[key] for key in totals)))
    for rule,r in per_rule.items():
        heuristics.append((rule,*(r[k]for k in ("n","correct","legal","feasible","both","changed","gain","harm","unchanged_result"))))
    checks.update(design=dict(totals),policies={k:dict(v)for k,v in per_rule.items()},
        pressure={str(q)+"_"+k:dict(v)for (q,k),v in sorted(stress.items())},
        failure_reasons=dict(Counter(evaluate_reason(e["case"])for e in events)),
        number_of_feasible_options=dict(Counter(sum(o.feasible for o in solve(c["case"]))for c in events)),
        winning_ties=ties,matched_projection_changed_choice=same_projection,
        stale_bind_infeasible=sum(r[7]!="ok" for r in locked),
        stale_cannot_pay_now=sum(r[7] in ("material","cash","none") for r in locked),
        post_lock_changes=sum(r[3]!=r[4] for r in locked))
    assert totals["n"]==192 and totals["changed_optimum"]==184 and totals["lock"]==16
    assert totals["withdraw"]==32 and totals["withdraw_payable_fails"]>=10
    assert totals["conditional_tail"]>=24 and totals["recover_negative"]>=24
    assert not ties and same_projection>=64
    return checks,{
        "audit/assignment.csv":table("id edition 位置 group 类别 arm 正解 字节 题文散列 菜单散列 当前索引 物料索引 中窗索引 末窗索引",assign),
        "audit/contrast.csv":table("group 因素 可见最优 对照最优 换项 可见最优分 对照最优分 对照项在可见 可见项在对照 原政策 原政策状态 可行交付数 撤单状态 分支数 需分支改后续 预投影最小量 当选后直接最小量 当下合法数 全程可行数",counterfactual),
        "audit/policies.csv":table("group 类别 规则 选择 状态 正确 可支付 可行 双交付 改原项 当下物量 当下费用 当下附加",policies_rows),
        "audit/policy_totals.csv":table("规则 事件 正确 可支付 可行 双交付 改原项 仅本规则双交付 仅原政策双交付 改选但双交付不变",heuristics),
        "audit/lock.csv":table("group 类别 题内锁定 已更新原选 锁后干预 锁后状态 旧账先绑 旧绑现态 旧绑双交付 与新原选不同 锁前余量规则 锁前规则改原项",locked),
        "audit/pressure.csv":table("group 类别 物料轴 额外需求 原政策双交付 余量规则双交付 可达规则双交付 可见最优双交付 项0可行 项1可行 项2可行 项3可行",pressure),
        "audit/strata.csv":table("类别 "+" ".join(totals),row_summary),
    }


def evaluate_reason(e):
    return solve(e)[3].reason
