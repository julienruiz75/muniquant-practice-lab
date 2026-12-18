"""Horloge causale commune au flux et aux simulations V5."""
from collections import deque
from datetime import datetime
import math
import numpy as np

from desk.experts import seasonality
from moteur import events, N
from v3 import Signal, Moments


def condition(global_stats, local_stats, x, hurdle):
    """Compare une surprise locale à l'effet global. Au plus un motif par jour."""
    g, gt, gv, _ = global_stats.effects(x)
    l, lt, lv, _ = local_stats.effects(x)
    shared = (lt * gt > 0) & (abs(gt) >= 2.4) & (gv > 15)
    evidence = abs(lt) + shared * np.minimum(1.6, abs(gt) / 2)
    rank = np.where((lv > 4) & (evidence >= hurdle), evidence, 0)
    j = int(rank.argmax())
    if not rank[j]:
        return 0.
    return float(np.clip(.65*l[j] + .35*g[j] if shared[j] else l[j], -100., 100.))


class Stream(Signal):
    def __init__(self):
        super().__init__()
        self.short = [Moments(2*N, 32) for _ in range(5)]
        self.quick = Moments(2*N, 130)
        self.intensity = [Moments(N, 100) for _ in range(5)]
        self.global_intensity = Moments(N, 400)
        self.recent = deque(maxlen=240)
        self.extras = {}
        self.to_learn = None

    def opening(self, stamp, mid, batch):
        _, old = seasonality(self.daily, stamp, mid, batch)
        w = datetime.fromisoformat(stamp).weekday()
        v = events(stamp, batch)
        flags, amount = v[1:].ravel(), np.minimum(v[0], 2.)
        valid = any(e["window"] == "pre_open" and e["tradable_from_bar"] == stamp
                    and e.get("timestamp","") < stamp for e in batch)
        self.to_learn = (w, flags, amount, mid) if valid else None
        news = dict(slow=0., fast=0., intensity=0.)
        if valid:
            news.update(slow=condition(self.daily.pooled, self.daily.local[w], flags, 2.7),
                        fast=condition(self.quick, self.short[w], flags, 2.7),
                        intensity=condition(self.global_intensity, self.intensity[w], amount, 2.7))
        logs = np.asarray(self.recent, dtype=float)
        levels = dict(rank=0., trend=0., fade=0., band=0., revert=0.)
        if len(logs) >= 60:
            # La dernière clôture est connue avant l'ouverture de la séance.
            def quantile(window):
                a = logs[-window:]
                return 1-2*((a < logs[-1]).mean()+.5*(a == logs[-1]).mean())
            prices = logs[-90:]
            diff = np.diff(prices)
            travel = float(abs(diff[-20:]).sum())
            efficiency = (prices[-1]-prices[-21])/max(.001, travel)
            # Pente de rappel estimée sur données décalées, sans extrapolation explosive.
            state = prices[:-1] - prices[:-1].mean()
            speed = float(np.clip(-(state @ diff) / (.002 + state @ state), 0, .15))
            z = (prices.mean()-prices[-1])/max(.015, prices.std())
            levels.update(rank=20*float(np.median([quantile(n) for n in (40,90,180)])),
                          trend=48*efficiency, fade=15*z*max(0.,1-2*abs(efficiency)),
                          band=20*math.tanh(old["tilt"]),
                          revert=1e4*speed*(prices.mean()-prices[-1]))
        self.extras = {**old, **levels, **news}

    def open(self, stamp, mid, batch):
        if stamp.endswith(" 08:00"):
            self.opening(stamp, mid, batch)
        row = super().open(stamp, mid, batch)
        p = list(self.returns)
        jump = sum(p[-3:])/math.sqrt(max(1., self.slow*3))
        # Un choc sur volume inhabituel peut produire continuation ou épuisement.
        shock = jump * max(0., min(2., self.vol_z)) * 6
        row.update(self.extras, burst=float(shock),
                   reaction=float(row["pulse_bp"] if row["news_count"] else 0.))
        return row

    def close(self, mid, volume):
        last = self.current[1] == 11
        super().close(mid, volume)
        if last:
            if self.to_learn:
                w, flags, amount, opening = self.to_learn
                ret = float(np.clip(1e4 * math.log(mid/opening), -450, 450))
                self.short[w].update(flags, ret)
                self.quick.update(flags, ret)
                self.intensity[w].update(amount, ret)
                self.global_intensity.update(amount, ret)
            self.recent.append(math.log(mid))
            self.to_learn = None


def learn(h, batches, collect=True):
    model = Stream()
    rows = []
    for r in h.itertuples(index=False):
        view = model.open(r.timestamp, r.open, batches.get(r.timestamp, ()))
        if collect:
            rows.append(view)
        model.close(r.close, r.volume_lots)
    return model, rows
