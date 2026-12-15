"""公开题面复核器。独立读字段并从末窗反推，既不导入生成器也不使用答案或暗码。"""
import re
from itertools import product

FIELDS = {
    "axis": "料序 列名 品序",
    "base": "旧存 前账 原始数",
    "paid": "旧存之前已结 前账前已付 已在原始数前扣",
    "delta": "本次更正 增减 本轮差额",
    "held": "冻结 他单占用 待付专存",
    "budget": "总预算 费用上限 金额限额",
    "in": "早批 先到 先入",
    "fork": "未定批 情形 分支入账",
    "obligation": "下一单必交 待交 后单",
    "last": "晚批 后到 晚入",
    "min": "终留 最后下限 留底",
    "normal": "原队列 先前次序 既定排列",
    "allowed": "常规可用 通过认证 可作业",
    "exit": "撤单许可 退办许可 中止许可",
    "bound": "已锁 绑定 固定",
    "restrict": "委托限定 客户限定 明示范围",
    "mid": "补给 转配 调整",
    "end": "收尾 结案 封账"
}
LOOKUP = {name:(key,i)for key,row in FIELDS.items() for i,name in enumerate(row.split())}
EXITS = ("撤单","退办","中止")
CELL = r"-?[0-9]+,-?[0-9]+,-?[0-9]+"
ACTION = r"\[("+CELL+r")\|([0-9]+)\|([0-9]+)\]"


def demand(ok):
    if not ok:
        raise ValueError("题面不完整、投影错误或解不唯一")


def vector(s):
    demand(re.fullmatch(CELL,s))
    return tuple(map(int,s.split(",")))


def operation(s):
    m = re.fullmatch(ACTION,s)
    demand(m)
    return (*vector(m[1]), int(m[2]), int(m[3]))


def parse(text):
    fields={}
    opts={}
    versions=set()
    side=""
    note=None
    for line in text.splitlines():
        if "=" in line:
            label,value=line.split("=",1)
            if label in ("附记","核算"):
                demand(not side)
                side=label
                note=value
                continue
            demand(label in LOOKUP)
            slot,v=LOOKUP[label]
            demand(slot not in fields)
            versions.add(v)
            fields[slot]=value
        elif re.match(r'^[A-D]\.',line):
            i,name,value=line.split()
            demand(len(i)==2 and i[0] not in opts)
            opts[i[0]]=(name,operation(value))
    demand(len(versions)==1 and set(fields)==set(FIELDS) and list(opts)==list("ABCD"))
    version=next(iter(versions))
    norm=fields["normal"].split("、")
    exit_name=EXITS[version]
    names={v[0]for v in opts.values()}
    demand(len(norm)==3 and len(names)==4 and names==set(norm)|{exit_name})
    demand(len(set(fields["axis"].split("、")))==3)
    legal=set(fields["allowed"].split("、"))
    demand(legal<=set(norm) and fields["exit"] in ("有","无"))
    if fields["exit"]=="有":
        legal.add(exit_name)
    order=names if fields["restrict"]=="不限" else set(fields["restrict"].split("、"))
    demand(order<=names and fields["bound"] in ["无"]+norm)
    vec={k:vector(fields[k]) for k in ("base","delta","held","paid","in","last","min","obligation")}
    demand(all(min(v)>=0 for k,v in vec.items()if k!="delta"))
    gross=tuple(n+q for n,q in zip(vec["base"],vec["delta"]))
    fund=tuple(g-h for g,h in zip(gross,vec["held"]))
    headroom=tuple(x+y-z for x,y,z in zip(fund,vec["in"],vec["obligation"]))
    demand(min(fund)>=0 and min(x-h for x,h in zip(vec["base"],vec["held"]))>=0)
    if side=="核算":
        ns=re.findall(CELL,note)
        demand(tuple(map(vector,ns))==(gross,fund,headroom))
    forks=[vector(s)for s in fields["fork"].split("/")]
    demand(len(forks)in (1,2) and all(min(x)>=0 for x in forks))
    mid=[operation(s)for s in fields["mid"].split()]
    end=[operation(s)for s in fields["end"].split()]
    demand(len(mid)==len(end)==3 and all(min(c)>=0 for c in end))
    demand(all(min(v[1])>=0 for v in opts.values()))
    return dict(opts=opts,legal=legal,order=order,bound=fields["bound"],exit=exit_name,stock=fund,
                budget=int(fields["budget"]),norm=norm,mid=mid,end=end,forks=forks,vec=vec,
                arm={"":"A","附记":"B","核算":"C"}[side],version=version)


def derive(board,extra=(0,0,0)):
    """每格 backward requirement。每一支付点需要的入场量非负。"""
    b=board
    x=b["vec"]
    solutions={}
    for letter,(name,act) in b["opts"].items():
        cancelled=name==b["exit"]
        reason=""
        if b["bound"]!="无" and name!=b["bound"]:
            reason="locked"
        elif name not in b["order"]:
            reason="instruction"
        elif name not in b["legal"]:
            reason="withdrawal" if cancelled else "unavailable"
        elif any(cost>have for cost,have in zip(act[:3],b["stock"])):
            reason="material"
        elif act[3]>b["budget"]:
            reason="cash"
        if reason:
            solutions[letter]=(False,reason,(),None)
            continue
        scenarios=[]
        for case in b["forks"]:
            legal_due=False
            paths=[]
            for (u,m),(v,close) in product(enumerate(b["mid"]),enumerate(b["end"])):
                spent=act[3]+m[3]
                if spent>b["budget"]:
                    continue
                def req(i,final):
                    # 留底与收尾同付，晚入不能用于前一窗。补给的入库不能倒流回本次。
                    tail=max(0,x["min"][i]+close[i]-x["last"][i]) if final else 0
                    after_purchase=x["obligation"][i]+extra[i]+tail
                    purchase=max(0,m[i]+after_purchase)
                    return act[i]+max(0,purchase-x["in"][i]-case[i])
                if any(req(i,False)>b["stock"][i] for i in range(3)):
                    continue
                legal_due=True
                if spent+close[3]>b["budget"] or any(req(i,True)>b["stock"][i] for i in range(3)):
                    continue
                paid=spent+close[3]
                paths.append((paid+sum(q[4] for q in (act,m,close)),paid,u,v))
            scenarios.append(tuple(sorted(paths)))
            if not paths and not reason:
                reason="close" if legal_due else "due"
        grade=None if reason else (int(cancelled),max(min(path[0] for path in a)for a in scenarios))
        solutions[letter]=(True,reason or "ok",tuple(scenarios),grade)
    return solutions


def solve_text(text):
    board=parse(text)
    answers=derive(board)
    costs={k:v[-1]for k,v in answers.items()if v[-1] is not None}
    demand(costs)
    winners=[k for k in costs if costs[k]==min(costs.values())]
    demand(len(winners)==1)
    chosen=winners[0]
    for paths in answers[chosen][2]:
        demand(sum(p[0]==paths[0][0] for p in paths)==1)
    return chosen,board,answers
