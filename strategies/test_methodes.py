"""Protocol controls with no network calls."""
import unittest
import numpy as np
import pandas as pd
from marche import load, features, WARM, LENGTH, HOME, replay
from comparer import fit, OUT
from duos import mix


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.px,cls.d,cls.f,cls.core=load()
        cls.x,cls.y=features(cls.d,cls.f,cls.core)
        cls.signals=pd.read_csv(OUT/"cibles.csv",index_col=0)
        cls.windows=pd.read_csv(OUT/"blocs.csv")

    def test_baseline(self):
        old=pd.read_csv(HOME.parent/"results"/"windows.csv").query('model=="hybrid"')
        ref=self.windows.query('code=="s00" and scenario=="normal"')
        for metric in ["sr","return_pct","drawdown_pct","fees_usd","completed"]:
            np.testing.assert_allclose(old[metric],ref[metric],atol=1e-6,rtol=0)

    def test_future_changes(self):
        # Corrupt close/high/volume today and all following days. Only
        # tomorrow's news and later are changed. Today's decision must match.
        d,f,core=self.d.copy(),self.f.copy(),self.core.copy()
        cutoff=len(d)-LENGTH
        d.loc[cutoff:,["close","high","low"]]*=1.5
        d.loc[cutoff:,"volume_lots"]+=250
        f.iloc[cutoff+1:]=~f.iloc[cutoff+1:]
        core[cutoff+1:]=0
        alt,target=features(d,f,core)
        changed=fit(alt,target)
        for key,v in changed.items():
            np.testing.assert_array_equal(v[WARM:cutoff+1],self.signals[key].iloc[:cutoff+1-WARM])

    def test_shifted_runs(self):
        table=pd.read_csv(OUT/"glissant.csv")
        assert table.groupby("code").size().eq(239).all()
        for code in self.signals:
            rolling=table[table.code==code].iloc[::34]
            actual=self.windows.query("code==@code and scenario=='normal'")
            np.testing.assert_allclose(rolling.sr,actual.sr)

    def test_replay(self):
        for name in self.signals:
            stats,eq,ret,lots=replay(self.px[-2040:],self.signals[name].values[-170:])
            self.assertTrue(np.all(lots[:11]==0))
            self.assertEqual(lots[-1],0)
            self.assertLessEqual(np.abs(np.diff(lots)).max(),5)
            self.assertAlmostEqual(np.prod(1+ret),eq[-1]/1e6)
            self.assertGreaterEqual(stats["fees_usd"],0)

    def test_grid(self):
        grid=pd.read_csv(OUT/"duos.csv")
        self.assertEqual(len(grid),396)
        ranking=pd.read_csv(OUT/"classement.csv",index_col=0)
        for side,weight in (("a",100),("b",0)):
            u=grid[grid.weight_a==weight]
            for metric in ["median","stress","recent","last"]:
                np.testing.assert_allclose(u[metric],ranking.loc[u[side],metric],atol=1e-7)
        for i in range(11):
            a=self.signals.s00.to_numpy()
            b=self.signals.s06.to_numpy()
            np.testing.assert_array_equal(mix(a,b,i),mix(b,a,10-i))

    def test_duo(self):
        raw=pd.read_csv(HOME/"duo_80_20"/"backtests.csv")
        grid=pd.read_csv(OUT/"duos.csv")
        recent=grid.query("a=='s00' and b=='s01' and weight_a==80").iloc[0].recent
        self.assertAlmostEqual(raw.sr.tail(3).mean(),recent,places=6)

if __name__=="__main__":
    unittest.main()
