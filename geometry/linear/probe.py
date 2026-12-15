"""数值几何观察的固定 R / P / V 线性探针。输入中无答案和样本索引。"""
from __future__ import annotations
from fractions import Fraction
from math import exp, fsum, sqrt, isfinite

CLASSES = "LCRN"
VIEWS = ("original", "permutation", "mirror", "size")
ARMS = ("R","P","V")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def change(scene, mode):
    need(mode in VIEWS, "view")
    a,b,h,v = scene["camera"]
    x,y,z,r,s = scene["marker"]
    boxes = scene["boxes"]
    if mode == "mirror":
        x = -x
        boxes = [[-j,d,e,-i,k,l] for i,d,e,j,k,l in boxes]
    if mode == "size":
        a,b = 2*a,2*b
        x,y,z,r,s = (q*2 for q in (x,y,z,r,s))
        boxes = [[v*2 for v in box] for box in boxes]
    if mode == "permutation":
        boxes = list(reversed(boxes))
    return dict(camera=[a,b,h,v],marker=[x,y,z,r,s],boxes=boxes)


def reflected(label, mode):
    need(label in CLASSES and mode in VIEWS, "view category")
    if mode == "mirror" and label in ("L","R"):
        return "R" if label == "L" else "L"
    return label


def intersects(endpoint, box):
    # 线段 t*endpoint，t 在三个闭区间中需同时可取；零方向单独判断。
    lo,hi = Fraction(0),Fraction(1)
    for axis,d in enumerate(endpoint):
        a,b = box[axis],box[axis+3]
        if d == 0:
            if a > 0 or b < 0:
                return False
            continue
        left,right = sorted((Fraction(a,d),Fraction(b,d)))
        lo,hi = max(lo,left),min(hi,right)
        if lo>hi:
            return False
    return True


def features(scene, kind):
    need(kind in ARMS and set(scene)=={"camera","marker","boxes"},"input")
    near,far,h,v = scene["camera"]
    x,y,z,r,s = scene["marker"]
    boxes = scene["boxes"]
    need(len(boxes)==3 and all(len(b)==6 for b in boxes) and z>0 and h>0 and v>0,"shape")
    if kind=="R":
        return [near,far,h,v,x,y,z,r,s]+[u for b in boxes for u in b]
    pts = ((x,y,z),(x-r,y,z),(x+r,y,z),(x,y-s,z),(x,y+s,z))
    xy = [(16*i/(h*z), 16*j/(v*z)) for i,j,_ in pts]
    out = [q for pair in xy for q in pair]
    out.extend(int(abs(px)<=1 and abs(py)<=1 and near<=z<=far) for px,py in xy)
    out.extend([int(near<=z<=far), abs(xy[0][0])])
    if kind=="V":
        out.extend(int(any(intersects(p, box) for box in boxes)) for p in pts)
    return out


def normalize(x, means, scales):
    return [1.0]+[(v-m)/s for v,m,s in zip(x,means,scales,strict=True)]


def logits(w, x):
    return [sum(a*b for a,b in zip(row,x,strict=True)) for row in w]


def fit(train, kind):
    need(len(train)>1 and {y for _,y in train}==set(CLASSES),"training")
    xx = [features(obs,kind) for obs,_ in train]
    cols = list(zip(*xx,strict=True))
    length=len(train)
    means=[fsum(c)/length for c in cols]
    std=[sqrt(fsum((v-m)**2 for v in c)/length) for c,m in zip(cols,means,strict=True)]
    scales=[s if s>=1e-7 else 1. for s in std]
    rows=[(normalize(row,means,scales),CLASSES.index(pair[1])) for row,pair in zip(xx,train,strict=True)]
    weights=[[0.]*(1+len(cols)) for _ in CLASSES]
    for epoch in range(40):
        rate=.06/(1+.15*epoch)
        for x,target in rows:
            v=logits(weights,x)
            maximum=max(v)
            ps=[exp(q-maximum) for q in v]
            den=sum(ps)
            for i,w in enumerate(weights):
                delta=ps[i]/den - float(target==i)
                for j,maxis in enumerate(x):
                    w[j]-=rate*(delta*maxis+(.001*w[j] if j else 0.))
    need(all(isfinite(v) for w in weights for v in w),"convergence")
    return dict(arm=kind,mean=means,scale=scales,weights=weights)


def predict(model, obs):
    data=normalize(features(obs,model["arm"]),model["mean"],model["scale"])
    v=logits(model["weights"],data)
    return CLASSES[max(range(4),key=lambda k:v[k])]
