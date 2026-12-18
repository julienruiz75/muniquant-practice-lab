"""Grille déterministe. Aucun paramètre n'est choisi à partir du bloc testé."""
from dataclasses import dataclass
from itertools import product
from math import copysign
from moteur import CAPITAL, LOT
from desk.allocation import decide as v4


@dataclass(frozen=True)
class Plan:
    name: str
    family: str
    kind: str
    fields: tuple
    threshold: float
    weight: float = 1.
    friction: float = 0.


def grid():
    for ref in ("duo", "rotation", "structure_intra"):
        yield Plan(ref, ref, "v4", (), 0)
    for field in ("slow","fast","intensity","rank","trend","fade","revert","band",
                  "burst","reaction","calendar_bp","anchor_bp"):
        for t in (4,8,12,16):
            yield Plan(f"{field}_{t}", field, "solo", (field,), t)
    for signal,price in product(("slow","calendar_bp","effect_bp","blend"),
                                ("band","rank","revert")):
        family = f"{signal}_{price}"
        for w,step,fee in product((.6,1.),(10,18),(0,5)):
            name = f"{family}_w{round(w*10)}_s{step}_f{fee}"
            yield Plan(name, family, "budget", (signal,price), step, w, fee)
    # Trois familles de réaction au cours de la séance.
    for field in ("reaction","burst","exhaustion"):
        for t,f in product((5,10,15),(0,5)):
            yield Plan(f"overlay_{field}_{t}_{f}", "overlay_"+field, "overlay", (field,), t, 1., f)
    for group in (("slow","rank"), ("calendar_bp","band"), ("fast","revert"),
                  ("intensity","fade"), ("calendar_bp","anchor_bp"), ("slow","reaction"),
                  ("fast","trend"), ("band","exhaustion"), ("slow","rank","reaction"),
                  ("calendar_bp","fade","burst"), ("fast","intensity","rank"),
                  ("calendar_bp","revert","band")):
        key = "+".join(group)
        for t in (5,10,15):
            yield Plan(f"{key}_{t}", key, "team", group, t)


PLANS = {p.name:p for p in grid()}
TEAMS = tuple(p for p in PLANS.values() if p.kind == "team")


def vote(score, t):
    return int(copysign(1,score)) if abs(score) >= t else 0


def value(row, key):
    if key == "exhaustion":
        return -row["burst"]
    if key == "blend":
        return .5*row["slow"] + .3*row["fast"] + .2*row["intensity"]
    return row[key]


def sleeves(row, plan):
    # Même budget pour chaque émetteur. Trois voix unanimes donnent deux lots
    # au maximum. La troisième s'abstient dans ce seul cas, avant routage.
    n = len(plan.fields)
    if row["mid"]*LOT*1.00025*n > .20*CAPITAL:
        return (0,)*n
    q = tuple(vote(value(row,k), plan.threshold) for k in plan.fields)
    return q[:2]+(0,) if abs(sum(q)) == 3 else q


def target(row, old, spec, remaining):
    if spec.kind == "v4":
        if spec.name == "structure_intra":
            # V4 calcule une moyenne IA avant son branchement. Structure
            # utilise seulement anchor_bp + calendar_bp, jamais cette moyenne.
            row = dict(row,ridge_bp=0.,mlp_bp=0.,boost_bp=0.)
        return v4(row, old, spec.name, remaining)[0]
    if spec.kind == "team":
        return sum(sleeves(row, spec))
    cap = min(2, int(.20*CAPITAL/(row["mid"]*LOT*1.00025)))
    if cap < 1:
        return 0
    if spec.kind == "solo":
        return vote(value(row,spec.fields[0]), spec.threshold)
    vol = row["vol_ratio"]
    if spec.kind == "overlay":
        base = vote(row["calendar_bp"],5) + vote(row["anchor_bp"],5)
        score = value(row,spec.fields[0])
        if row["hour"] and vol >= 2.2:
            return 0
        if vol >= 1.55:
            cap = 1
        want = base + vote(score, spec.threshold)
        if abs(score) < spec.threshold + spec.friction and old == base:
            want = base
    else:
        if row["hour"]:
            return max(-cap,min(cap,old))
        event, anchor = [value(row,k) for k in spec.fields]
        # Le meilleur lot maximise signal*q - pénalité de risque - coût du changement.
        edge = spec.weight*event + anchor
        variance = min(2.5,max(.5,(row["sigma_day"]/125.)**2))
        def utility(q):
            return (edge*q - .5*spec.threshold*variance*q*q - spec.friction*abs(q-old),
                    -abs(q-old),-abs(q))
        want = max(range(-cap,cap+1),key=utility)
    return max(-cap,min(cap,want))


def order_policy(row, old, mode, remaining):
    if mode == "cash" or remaining <= 0:
        return 0,"abstention"
    spec = PLANS[mode]
    return int(target(row,old,spec,remaining)),spec.family


def schedule(rows, plan):
    import numpy as np
    if plan.kind == "team":
        arms = np.asarray([sleeves(r,plan) for r in rows], dtype=int)
        arms[0] = 0
        return arms.sum(axis=1),arms
    out = np.zeros(len(rows), dtype=int)
    for k in range(1,len(rows)):
        out[k] = target(rows[k], int(out[k-1]), plan, len(rows)-k)
    return out,None
