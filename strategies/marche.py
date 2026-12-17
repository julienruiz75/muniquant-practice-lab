"""Features available at the opening. The target y is observable only after close."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME.parent / "muniquant_qualifier_history"))
from research import data, replay, FEE, LENGTH

WARM = 206
BLOCKS = 8
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri")


def load():
    p, d, f, core = data()
    assert len(d) == WARM + BLOCKS * LENGTH
    return p[["open", "close"]].to_numpy(), d, f, core


def features(d, f, core):
    x = pd.DataFrame(index=d.index)
    last = d.close.shift(1)
    x["core"] = core
    x["inv"] = f["INVENTORIES.pre_open.negative"].astype(int)
    x["thu"] = np.where(d.weekday == "Thu",
                        np.where(f["SUPPLY_DISRUPTION.after_close.positive"], -1, 1), 0)
    x["fri"] = np.where(d.weekday == "Fri",
                        np.where(f["ENERGY_COSTS.pre_open.positive"], 1, -1), 0)
    for day in DAYS:
        x[day] = (d.weekday == day).astype(int)
    for k in (3, 10, 20, 60, 120, 180):
        x[f"z{k}"] = (last.rolling(k).mean()-last)/last.rolling(k).std()
    x["z"] = x[["z60", "z120", "z180"]].mean(axis=1, skipna=False)
    x["ret1"] = last.pct_change()*10000
    x["vol"] = x.ret1.ewm(halflife=12, min_periods=5).std().fillna(125).clip(70, 300)
    x["range"] = ((d.high-d.low)/d.open).shift(1)*10000
    x["volume"] = d.volume_lots.shift(1)
    for name in ("INVENTORIES.pre_open.positive", "INVENTORIES.after_close.negative",
                 "ENERGY_COSTS.pre_open.negative", "ENERGY_COSTS.after_close.positive",
                 "SUPPLY_DISRUPTION.after_close.negative", "SUPPLY_DISRUPTION.pre_open.positive"):
        x[name] = f[name].astype(int)
    return x.replace([np.inf,-np.inf],np.nan).fillna(0.), 10000*(d.close/d.open-1).to_numpy()


def lots(raw):
    return np.clip(np.rint(raw), -3, 2).astype(int)


def inventory(x):
    # The original strategy's tilt is rounded before adding lots.
    return lots(x.core.to_numpy()+np.clip(np.rint(x.z.to_numpy()),-2,2))


def dynamic_size(x, forecast, scale=15):
    # Convert expected basis points to integer target; shrink at high volatility.
    budget = np.clip(120/x.vol.to_numpy(), .45, 1.25)
    return lots(np.asarray(forecast)*budget/scale)


def net_proxy(target, y):
    """Previous forecasts' fixed-unit daily returns, for experts' relative weights."""
    return target*y - np.abs(np.diff(target, prepend=0))*2.5
