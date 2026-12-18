import unittest, io, contextlib, json, time
from unittest.mock import Mock
from moteur import *
from recherche import replay
from observer import Observer,stream,capture

class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h,cls.ns=load(PRACTICE)
        # Un bloc complet de 2040 observations, après 206 jours de chauffe.
        cls.split=206*12
        cls.h=h.iloc[:cls.split+LENGTH]
        cls.X,_=design(cls.h,cls.ns)
        cls.model=Forecast(cls.X,cls.h,cls.split)
        cls.test=cls.h.iloc[cls.split:]
        cls.pred=cls.model.predict(tuple(a[cls.split:] for a in cls.X))

    def test_calendar(self):
        self.assertEqual(following("2026-12-18 19:00"),"2026-12-21 08:00")

    def test_reject_future(self):
        date="2026-12-17 10:00"
        e=dict(category="MACRO",sentiment="negative",timestamp="2026-12-17 09:33",
               window="intraday",strength=.7,tradable_from_bar=date)
        self.assertEqual(events(date,[e]).sum(),.7)
        self.assertEqual(events(date,[dict(e,timestamp=date),dict(e,tradable_from_bar="2026-12-17 11:00")]).sum(),0)

    def test_no_leakage(self):
        stop=self.split
        g=self.h.copy()
        g.loc[stop:,"close"]*=1.8
        g.loc[stop:,"open"]*=1.8
        X=[a.copy() for a in self.X]
        for a in X:
            a[stop:]=100
        recal=Forecast(X,g,stop)
        for z in ("daily","hourly"):
            np.testing.assert_allclose(getattr(recal,z),getattr(self.model,z))
        self.assertEqual(recal.effects,self.model.effects)

    def test_timing_volume_and_news(self):
        state=State()
        stamp="2026-12-17 10:00"
        state.inputs("2026-12-17 08:00",[])
        for i in range(10):
            state.close("2026-12-17 09:00",1700,10)
        state.close("2026-12-17 09:00",1700,200)
        e=dict(category="MACRO",sentiment="negative",timestamp="2026-12-17 09:33",
               window="intraday",strength=.7,tradable_from_bar=stamp)
        a=state.inputs(stamp,[e])
        b=state.inputs(following(stamp),[])
        self.assertGreater(a[3],2)
        self.assertAlmostEqual(a[1][:N].sum(),.7)
        self.assertAlmostEqual(b[1][N:2*N].sum(),.7)
        self.assertEqual(b[1][:N].sum(),0)

    def test_risk(self):
        def lots(ratio,equity=CAPITAL,news=0,mode="reactif"):
            return target((40,news,0,ratio,1,50,40),0,1800,equity,mode)[0]
        self.assertEqual(lots(1),2)
        self.assertEqual(lots(1.6),1)
        self.assertEqual(lots(2.2),0)
        self.assertEqual(lots(1,950000),0)
        self.assertEqual(lots(1,news=-20),-2)
        self.assertEqual(lots(1,news=-20,mode="sans_news_intra"),2)

    def test_roundtrip(self):
        b=Book()
        b.change(2000,2)
        b.change(2000,-2)
        b.change(2000,0)
        self.assertAlmostEqual(b.cash,CAPITAL-100)
        self.assertEqual(b.trades,2)

    def test_readonly_and_replay(self):
        first=self.test.timestamp.iloc[0]
        _,state=design(self.h.iloc[:self.split],self.ns)
        agent=Observer(state,self.model,first)
        data=[dict(type="snapshot",state="ready",step=-1,news=self.ns[first])]
        for j,r in enumerate(self.test.itertuples()):
            nxt=following(r.timestamp)
            data.append(dict(type="tick",mid=r.close,step=j,volume=r.volume_lots,
                             news=self.ns.get(nxt,[]),qualifier=dict(bar=r.timestamp,next_bar=nxt)))
        c=Mock(spec=["stream","account","request"])
        c.request.return_value={"manual":{"pnl_pct":1.5},"bots":[{"id":2,"pnl":55,"key":"NEVER_LOG"}]}
        c.stream.return_value=iter(data)
        c.account.return_value={"position":20,"key":"NEVER_LOG","history":[{"qty":5,"key":"NEVER_LOG"}]}
        f=io.StringIO()
        start=time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            stream(c,agent,f)
        print("2040 ticks et journal en mémoire, secondes",round(time.perf_counter()-start,3))
        self.assertNotIn("NEVER_LOG",f.getvalue())
        records=[json.loads(line) for line in f.getvalue().splitlines()]
        samples=[r for r in records if r.get("type")=="account"]
        self.assertEqual(samples[0]["manual"]["pnl_pct"],1.5)
        self.assertEqual(samples[0]["bots"][0]["pnl"],55)
        self.assertTrue(all(call.args==("GET","/bots") for call in c.request.call_args_list))
        decisions=[r for r in records if "paper_lots" in r]
        stats,eq,positions=replay(self.test,list(zip(*self.pred)),"reactif")
        np.testing.assert_allclose([r["paper_equity"] for r in decisions],eq[1:],rtol=0,atol=.00001)
        self.assertEqual([r["paper_lots"] for r in decisions],positions[1:]+[0])
        self.assertEqual(stats["completed"],agent.book.trades)
        self.assertTrue(records[-1]["complete"])

    def test_gap(self):
        stamp=self.test.timestamp.iloc[0]
        a=Observer(State(),self.model,stamp)
        a.initialize([])
        msg=dict(step=0,mid=1800,recovered=True)
        self.assertEqual(a.tick(msg)["paper_lots"],0)
        self.assertIsNone(a.tick(msg))
        with self.assertRaises(ValueError):
            a.tick(dict(msg,step=2))

if __name__=="__main__":
    unittest.main()
