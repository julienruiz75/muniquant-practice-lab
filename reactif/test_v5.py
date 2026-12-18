"""Tests V5. Aucune socket, aucun identifiant requis pour les simulations."""
import copy
import json
import unittest
from unittest.mock import Mock
import numpy as np

from competition import evaluate
from donnees import audit
from moteur import CAPITAL, LENGTH, PRACTICE
from pilote_v3 import Broker, run
from test_v3 import Serveur
from v5.cli import verify
from v5.ledger import matrix, independent
from v5.pilot import messages, Pilot
from v5.plans import PLANS, TEAMS, schedule, sleeves
from v5.signals import learn
from v5.study import choose, NAMES, OUT


class Methods(unittest.TestCase):
    def test_decisions_are_unique_and_bounded(self):
        self.assertEqual(len(PLANS),201)
        self.assertEqual(len(TEAMS),36)
        for p in TEAMS:
            for a in (-1,1):
                row={k:25*a for k in p.fields}
                row.update(mid=1800.,burst=-a*25 if "exhaustion" in p.fields else a*25)
                self.assertEqual(sum(sleeves(row,p)),2*a)
                self.assertFalse(any(sleeves(dict(row,mid=6000.),p)))

    def test_reference_ledger(self):
        rng=np.random.default_rng(42)
        for scenario in range(5):
            n=205
            price=1800+rng.normal(0,4,n+1).cumsum()
            q=rng.integers(-2,3,(12,n))
            q[:,0]=0
            lag=scenario%3
            mask=rng.random(n)<.11
            stats,returns,net=matrix(price[:-1],price[1:],q,5.,lag,mask)
            for i,t in enumerate(q):
                delayed=np.roll(t,lag)
                delayed[:lag]=0
                for j in np.flatnonzero(mask):
                    delayed[j]=delayed[j-1] if j else 0
                st,r,_,pos,_,_=evaluate(price[:-1],price[1:],delayed,5.)
                np.testing.assert_array_equal(pos,net[i])
                np.testing.assert_allclose(r,returns[i],atol=1e-12)
                for k,v in stats.items():
                    self.assertAlmostEqual(float(v[i]),float(st[k]),places=7,msg=k)

    def test_fallback_stop_and_liquidation(self):
        px=np.array([1800.,1800.,800.,2200.,2500.])
        stats,_,q=matrix(px[:-1],px[1:],np.array([[0,2,2,2]]))
        self.assertTrue(stats["arret"][0])
        self.assertEqual(q[0].tolist(),[0,2,0,0])

    def test_duplicate_actions_rejected(self):
        px=np.full(5,1900.)
        votes=np.array([[0,0,0],[1,-1,1],[-1,1,-1],[0,0,0],[0,0,0]])
        result,_=independent(px,px,votes)
        self.assertGreater(result["rejets"],0)

    def test_asynchronous_portfolios(self):
        px=np.full(6,1800.)
        votes=np.array([[0,0],[1,-1],[1,-1],[0,0],[0,0],[0,0]])
        first,q=independent(px,px,votes)
        late,r=independent(px,px,votes,stagger=True)
        self.assertEqual(first["fills"],4)
        self.assertTrue((q==0).all())
        self.assertEqual(late["peak_lots"],1)
        self.assertEqual(r.tolist(),[0,1,0,-1,0,0])

    def test_no_candidate(self):
        n=len(NAMES)
        self.assertEqual(choose([(np.ones(n),np.zeros(n,dtype=bool))]*3)[0],"cash")
        self.assertEqual(choose([(-np.ones(n),np.ones(n,dtype=bool))]*3)[0],"cash")


@unittest.skipUnless((OUT/"selection.json").exists(), "Générer le rapport V5 du Practice")
class V5Practice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h,cls.b,cls.meta=audit(PRACTICE)
        cls.mode=verify(cls.meta,OUT,"auto")
        cls.model,_=learn(cls.h.iloc[:-LENGTH],cls.b,False)
        with np.load(OUT/"dernier.npz") as z:
            cls.names=z["labels"].tolist()
            cls.returns=z["returns"]
            cls.lots=z["lots"]

    def test_hash_mismatch(self):
        with self.assertRaises(ValueError):
            verify(dict(hashes={}),OUT,"auto")

    def test_v4_references(self):
        import pandas as pd
        path=OUT.parent/"desk"/"scenarios.csv"
        if not path.exists():
            self.skipTest("Rapport V4 non généré")
        a=pd.read_csv(path)
        b=pd.read_csv(OUT/"scenarios.csv")
        for mode in ("duo","rotation","structure_intra"):
            for old,new in (("normal","standard"),("cout","double"),("retard","retard"),
                            ("stress","stress"),("extreme","extreme")):
                first=a[(a["mode"]==mode)&(a.scenario==old)].sort_values("bloc")
                second=b[(b["mode"]==mode)&(b.scenario==new)].sort_values("bloc")
                cols=["sr","dd_pct","net_pct","fees","trades","fills"]
                np.testing.assert_allclose(first[cols],second[cols],atol=1e-8,rtol=0)

    def test_choice_before_control(self):
        import pandas as pd
        a=pd.read_csv(OUT/"choix.csv")
        manifest=json.loads((OUT/"selection.json").read_text())
        self.assertEqual(a.fixe.tail(3).unique().tolist(),[manifest["fixed"]])
        self.assertTrue((a.roulant.head(2)=="duo").all())
        self.assertEqual(verify(self.meta,OUT,"fixe"),manifest["fixed"])
        self.assertEqual(verify(self.meta,OUT,"duo"),"duo")

    def test_future_and_unavailable_news(self):
        h=self.h.tail(LENGTH).head(120).copy()
        b=dict(self.b)
        stamp=h.timestamp.iloc[12]
        modified=dict(b)
        future=dict(next(iter(next(iter(b.values())))),timestamp="2099-01-01 08:00",tradable_from_bar=stamp)
        modified[stamp]=list(b.get(stamp,[]))+[future]
        _,a=learn(h,b)
        h.loc[h.index[72:],"close"]*=1.08
        h.loc[h.index[73:],"open"]*=1.08
        _,c=learn(h,modified)
        for spec in PLANS.values():
            np.testing.assert_array_equal(schedule(a,spec)[0][:72],schedule(c,spec)[0][:72])

    def test_all_shadows(self):
        agent=Pilot(copy.deepcopy(self.model),self.mode,5)
        flow=messages(self.h,self.b,agent)
        agent.init(next(flow))
        expected=CAPITAL*np.cumprod(1+self.returns,axis=1)
        for k,msg in enumerate(flow):
            row=agent.on_tick(msg)
            self.assertNotIn("X-API-Key",json.dumps(row,allow_nan=False))
            if k<LENGTH-1:
                np.testing.assert_array_equal(list(row["temoins"].values()),self.lots[:len(PLANS),k+1])
            if "bilans" in row:
                np.testing.assert_allclose([v[0] for v in row["bilans"].values()],
                                           expected[:len(PLANS),k],rtol=0,atol=.00006)
        print("V5 •",len(agent.books),"témoins • p99 hors réseau",round(np.percentile(agent.timing,99),3),"ms")

    def test_http_with_mock_transport(self):
        server=Serveur()
        client=server.client()
        self.addCleanup(client.http.close)
        broker=Broker(client,3)
        agent=Pilot(copy.deepcopy(self.model),self.mode,3)
        expected=CAPITAL*np.cumprod(1+self.returns[self.names.index(self.mode)])
        def flow():
            for msg in messages(self.h,self.b,agent):
                if msg["type"]=="snapshot":
                    yield msg
                    continue
                server.tick=msg
                k=msg["step"]
                if k==LENGTH-1 and server.x.pos:
                    server.x.order(LENGTH,msg["mid"],-server.x.pos,"liquidation",True)
                yield msg
                self.assertAlmostEqual(server.x.value(msg["mid"]),expected[k],places=5)
        client.stream=Mock(return_value=flow())
        run(client,agent,lambda _:None,broker,quiet=True)
        self.assertFalse(broker.frozen)
        self.assertFalse(server.x.rejects)
        self.assertAlmostEqual(server.x.cash,expected[-1],places=5)
        print("V5 •",server.actions,"ordres simulés • capital",round(server.x.cash,2))
