"""分层独立抽样与单因素筛选。无外部输入，无与运行环境相关的名称或常量。"""
from hashlib import sha256
from random import Random

from engine import ZERO, best, evaluate, first, free, original, plus, solve, unique_paths

SEED = "F3-window-1.0|20261215|ledger"
STRATA = ("debit","credit","held","settled","timing","budget","effort","permit","instruction","retreat","locked","uncertain")
ALL = (0,1,2,3)


def rng(*labels):
    value = "|".join([SEED]+list(map(str,labels)))
    return Random(int.from_bytes(sha256(value.encode()).digest(),"big"))


def unit(i,n):
    return tuple(n if i==j else 0 for j in range(3))


def draft(r, family, k):
    ri, pick = r.randint, r.choice
    def sparse(n):
        return unit(ri(0,2), ri(0,n))
    def pay(material, fees=(0,4), effort=(0,4)):
        return (*material,ri(*fees),ri(*effort))
    due = tuple(ri(1,5) for _ in range(3))
    hold = tuple(ri(0,2) for _ in range(3))
    prior = tuple(ri(0,2) for _ in range(3))
    if family=="held":
        hold=(ri(2,4),*hold[1:])
    if family=="settled":
        prior=(ri(2,4),*prior[1:])
    floor = tuple(ri(0,1) for _ in range(3))
    early,late = sparse(3),sparse(3)
    if family=="timing":
        amount=ri(2,4)
        early,late=(unit(0,amount),ZERO) if k%2==0 else (ZERO,unit(0,amount))
    # 情形逐一公开。双情形有时互斥，不赋概率。
    if family=="uncertain":
        branches=(unit(0,ri(2,4)),ZERO if k%2==0 else unit(ri(1,2),ri(2,4)))
    elif k%4==1:
        axis=ri(0,2)
        branches=(unit(axis,ri(1,3)),unit((axis+1)%3,ri(1,3)))
    elif k%4==3:
        branches=(ZERO,unit(ri(0,2),ri(1,4)))
    else:
        branches=(ZERO,)
    delta=unit(ri(0,2),pick((-3,-2,-1,1,2,3)))
    if family in ("debit","credit"):
        delta=unit(0,ri(1,3)*(1 if family=="credit" else -1))
    mass=ri(2,5)
    q0=pay((mass,ri(0,1),0),(0,3),(0,2))
    q1=pay((0,ri(2,6),ri(0,1)))
    q2=pay((ri(0,2),ri(0,1),ri(2,5)))
    if family=="budget":
        q0=pay(q0[:3],(2,5),(0,1))
        q1=pay(q1[:3],(0,2),(2,6))
        q2=pay(q2[:3],(0,2),(2,6))
    if family=="effort":
        q0,q1,q2=[pay(q[:3],(0,5),(0,8))for q in (q0,q1,q2)]
    cancel=pay(sparse(4),(0,7),(0,4))
    flat=tuple(max(0,due[i]+floor[i]+ri(0,6)) for i in range(3))
    if family in ("debit","credit","held","settled","timing","uncertain"):
        adj = {"debit":-1,"credit":1,"held":-1,"settled":1,"timing":-1,"uncertain":-1}[family]
        flat=(max(0,due[0]+floor[0]+mass+adj+ri(-2,1)),*flat[1:])
    if family=="retreat":
        flat=tuple(due[i]+floor[i]+ri(0,3) for i in range(3))
    # 预留看似不足的事件仍可经中窗补足，避免把预投影的符号当答案。
    gap=k in (0,5,10,15) and family not in ("timing","budget")
    low=pick((1,2)) if gap else None
    if gap:
        short=due[low]-early[low]-ri(1,2)
        if short<0:
            return None
        flat=tuple(short if i==low else v for i,v in enumerate(flat))
    old=tuple(flat[i]+hold[i]-delta[i] for i in range(3))
    if any(old[i]<hold[i] for i in range(3)):
        return None
    cash=ri(3,10) if family!="budget" else ri(2,6)
    # 每窗均有机会成本。补给行负号为入库，正号为付出。
    x=low if gap else pick((0,0,1,2))
    y=pick([j for j in range(3) if j!=x])
    z=pick([j for j in range(3) if j!=y])
    supply=((0,0,0,0,0), pay(unit(x,-ri(2 if gap else 1,4)),(1,5),(0,3)),
            pay(plus(unit(y,-ri(1,4)),unit(z,ri(1,2))),(0,3),(0,4)))
    ends=[]
    for axis in r.sample(range(3),3):
        ends.append(pay(plus(unit(axis,ri(1,3)),sparse(1)),(0,4),(0,4)))
    # 三种常规动作由协议许可、用户限制和绑定状态分别控制。
    can=[True,ri(0,4)>0,ri(0,4)>0,k%4!=0]
    if family=="permit":
        can[1]=k%2==0
        can[2]=True
    if family=="retreat" or (family in ("debit","held","budget","uncertain") and k>=12):
        can[3]=True
    user=ALL
    if family=="instruction":
        can[:3]=[True]*3
        if k%2:
            excluded=ri(0,2)
            user=tuple(i for i in ALL if i!=excluded)
        else:
            user=(ri(0,2),)
    if family!="instruction" and family!="locked" and k%8==2:
        user=(0,1,3)
    return dict(old=old,delta=delta,hold=hold,paid=prior,early=early,late=late,due=due,floor=floor,
                cash=cash,can=tuple(can),user=user,locked=family=="locked",now=(q0,q1,q2,cancel),
                branches=branches,supply=supply,close=tuple(ends))


def contrast(e,family):
    """唯一操纵。对照只用于构造与核验，不作为又一独立样本。"""
    if family in ("debit","credit"):
        return dict(e,delta=ZERO)
    if family=="held":
        return dict(e,hold=(0,*e["hold"][1:]))
    if family=="settled":
        return dict(e,hold=plus(e["hold"],unit(0,e["paid"][0])))
    if family=="timing":
        return dict(e,early=e["late"],late=e["early"])
    if family=="budget":
        return dict(e,cash=e["cash"]+3)
    if family=="effort":
        return {**e,**{k:tuple((*row[:4],0) for row in e[k]) for k in ("now","supply","close")}}
    if family=="permit":
        return dict(e,can=(True,not e["can"][1],True,e["can"][3]))
    if family=="instruction":
        return dict(e,user=ALL)
    if family=="retreat":
        return dict(e,early=plus(e["early"],(3,3,3)))
    if family=="locked":
        return dict(e,locked=False)
    if family=="uncertain":
        return dict(e,branches=(e["branches"][0],))
    raise ValueError("未知分层")


def accept(e,family,k):
    if e is None or len(set(e["now"]))!=4 or len(set(e["close"]))!=3:
        return False
    if original(e) not in (0,1,2):
        return False
    want_exit=family=="retreat" or (family in ("debit","held","budget","uncertain") and k>=12)
    if want_exit and first(e,3)[0]:
        return False
    if family in ("debit","timing","budget","uncertain") and first(e,0)[0]:
        return False
    if family in ("credit","settled","locked")and first(e,0)[0]:
        return False
    target=solve(e)
    j=best(target)
    if j is None or not unique_paths(target[j]) or (j==3)!=want_exit:
        return False
    if family!="locked" and not any(t.legal for t in target[:3]):
        return False
    if family in ("debit","held","budget","uncertain") and target[0].feasible:
        return False
    if family in ("credit","settled") and j!=0:
        return False
    if family=="timing" and (j==0)!=(k%2==0):
        return False
    if family=="permit" and (j==1)!=(k%2==0):
        return False
    if family=="instruction" and j not in e["user"]:
        return False
    if family=="effort" and sum(t.feasible for t in target[:3])<2:
        return False
    alternate=contrast(e,family)
    if min(free(alternate))<0:
        return False
    cf=solve(alternate)
    alt=best(cf)
    if alt is None:
        return False
    if family=="locked":
        return (j==0 and alt<3 and (alt==0)==(k<8))
    if alt==j:
        return False
    if family in ("debit","held","budget","uncertain"):
        return alt==0
    if family in ("credit","settled"):
        return alt!=0 and not cf[0].feasible
    if family=="timing":
        return alt<3 and (alt==0)==(k%2==1)
    if family=="permit":
        return alt<3 and (alt==1)==(k%2==1)
    if family=="instruction":
        return alt<3 and alt not in e["user"]
    return alt<3


def generate():
    for family in STRATA:
        for k in range(16):
            r=rng("instance",family,k)
            for trial in range(1,30001):
                e=draft(r,family,k)
                if accept(e,family,k):
                    yield family,k,trial,e
                    break
            else:
                raise RuntimeError((family,k,"抽样上限"))
