import unittest
from unittest.mock import Mock
import numpy as np
from bot import check_market, Engine, execute, offline, Paper
from research import data, candidates, replay, sharpe
from strategy import signal, daily_target, sized, tilt

OPEN="2026-12-17 08:00"
NEWS=dict(category="INVENTORIES",sentiment="negative",window="pre_open",
          timestamp="2026-12-17 07:25",tradable_from_bar=OPEN)
MARKET=dict(state="ready",step=-1,total_steps=2040,seconds_per_step=.5,
            qualifier=dict(session=1,next_bar="2026-12-16 08:00"))

class Check(unittest.TestCase):
    def setUp(self):
        self.engine=Engine([1700.]*180)

    def test_calendar_and_timing(self):
        self.assertEqual(signal("Thu",OPEN,[NEWS]),2)
        self.assertEqual(signal("Thu",OPEN,[dict(NEWS,sentiment="positive")]),-3)
        self.assertEqual(signal("Fri",OPEN,[NEWS]),0)
        self.assertEqual(signal("Thu",OPEN,[dict(NEWS,timestamp=OPEN)]),0)
        self.assertEqual(signal("Thu",OPEN,[dict(NEWS,window="after_close")]),0)
        self.assertEqual(signal("Thu",OPEN,[dict(NEWS,tradable_from_bar="2026-12-18 08:00")]),0)
        self.assertEqual(daily_target("Thu",OPEN,[],[1]*179+[30]),0)

    def test_filter(self):
        self.assertEqual(tilt([1]*180),0)
        self.assertEqual(tilt([1]*179+[30]),-2)
        self.assertEqual(tilt([30]*179+[1]),2)
        self.assertEqual(sized(-3,4000,1e6),-1)
        self.assertEqual(self.engine.limit(2,1700,959999),0)
        self.assertEqual(self.engine.limit(2,1700,1000000),0)

    def test_practice_only(self):
        check_market(MARKET)
        for m in [dict(MARKET,state="running"),dict(MARKET,qualifier=dict(session=2)),
                  dict(MARKET,total_steps=10),dict(MARKET,step=22)]:
            with self.assertRaises(ValueError):
                check_market(m)

    def test_gap_duplicate_recovery(self):
        e=self.engine
        self.assertIsNone(e.tick(dict(step=0,mid=100,recovered=True)))
        self.assertIsNone(e.tick(dict(step=0,mid=100)))
        self.assertEqual(e.tick(dict(step=1,mid=100)),0)
        with self.assertRaises(ValueError):
            e.tick(dict(step=4,mid=100))

    def test_personal_key_refused(self):
        c=Mock()
        c.account.return_value={"position":2}
        with self.assertRaises(ValueError):
            execute(c,self.engine,{},2)
        c.order.assert_not_called()

    def test_one_order_scoped_to_bot(self):
        c=Mock()
        acc=dict(position=8,bot=dict(position=-3),equity=1e6,max_clip=5)
        c.account.side_effect=[acc,dict(acc,bot=dict(position=2))]
        tick=dict(state="running",mid=1700,step=11,qualifier=dict(session=1,bar="2026-12-16 19:00"))
        c.market.return_value=tick
        self.assertEqual(execute(c,self.engine,tick,2),2)
        c.order.assert_called_once_with("buy",5)

    def test_stale(self):
        c=Mock()
        c.account.return_value=dict(bot=dict(position=0),equity=1e6,max_clip=5)
        c.market.return_value=dict(state="running",step=12,mid=100,qualifier=dict(session=1))
        execute(c,self.engine,dict(step=11,mid=100),2)
        c.order.assert_not_called()
        self.assertTrue(self.engine.pending_exit)

    def test_round_trip_cost(self):
        sim=Paper()
        sim.change(2000,2)
        sim.change(2000,-3)
        sim.change(2000,0)
        self.assertEqual(sim.trades,2)
        self.assertAlmostEqual(sim.cash,1e6-125)
        self.assertEqual(sharpe(np.zeros(30)),0)

    @unittest.skipUnless((__import__("pathlib").Path(__file__).parent / "muniquant_client.py").is_file(),
                         "Client officiel non distribué avec le dépôt")
    def test_client_local_exchange(self):
        """Real client and execution path, simulated HTTP routes, no socket."""
        import httpx,json,pandas as pd
        from datetime import date
        from research import ROOT
        from muniquant_client import Client
        p,d,f,b=data()
        frame=p.tail(2040).reset_index(drop=True)
        news=pd.read_csv(ROOT/"news.csv")
        groups={t:g.to_dict("records") for t,g in
                news[news.tradable_from_bar>=frame.timestamp[0]].groupby("tradable_from_bar")}
        engine=Engine(d.close.iloc[:-170].tolist(),date.fromisoformat(d.date.iloc[-170]))
        sim=Paper()
        orders=set()
        def backend(request):
            route=(request.method,request.url.path)
            self.assertEqual(request.headers["X-API-Key"],"local-simulation")
            if route==("GET","/account"):
                return httpx.Response(200,json=dict(position=sim.pos+1,bot=dict(position=sim.pos),
                    equity=sim.mark(tick["mid"]),max_clip=5))
            if route==("GET","/market"):
                return httpx.Response(200,json=tick)
            self.assertEqual(route,("POST","/orders"))
            body=json.loads(request.content)
            self.assertEqual(body["type"],"market")
            self.assertTrue(1<=body["qty"]<=5)
            self.assertNotIn(body["request_id"],orders)
            orders.add(body["request_id"])
            delta={"buy":1,"sell":-1}[body["side"]]*body["qty"]
            sim.change(tick["mid"],sim.pos+delta)
            return httpx.Response(200,json=dict(filled=body["qty"]))
        url="https://practice.invalid"
        with httpx.Client(base_url=url,transport=httpx.MockTransport(backend)) as http:
            with Client(url,"local-simulation",http=http) as c:
                for k,row in enumerate(frame.itertuples(index=False)):
                    q=dict(session=1,bar=row.timestamp)
                    if k<2039:
                        q.update(next_bar=frame.timestamp[k+1],next_weekday=frame.weekday[k+1])
                    tick=dict(state="running",mid=row.close,step=k,qualifier=q,
                              news=groups.get(q.get("next_bar"),[]))
                    want=engine.tick(tick)
                    if want is not None:
                        execute(c,engine,tick,want)
                sim.change(tick["mid"],0)
        self.assertEqual(sim.trades,99)
        self.assertAlmostEqual(sim.cash,1034853.446875,places=2)
        print(f"Client officiel sur serveur simulé : {len(orders)} ordres, "
              f"{sim.trades} trades, {sim.cash:.2f} USD")

    def test_no_future_price_leak(self):
        p,d,f,b=data()
        a=candidates(d,f,b)["hybrid"]
        d.loc[1400:,"close"]*=1.3
        np.testing.assert_array_equal(a[:1401],candidates(d,f,b)["hybrid"][:1401])

    def test_equity_every_hour_all_windows(self):
        ds=data()
        p,d,f,b=ds
        targets=candidates(d,f,b)["hybrid"]
        for offset in range(0,1360,170):
            i=len(d)-170-offset
            actual,count=offline(False,offset,ds)
            stats,expected,ret,lots=replay(p[["open","close"]].to_numpy()[12*i:12*(i+170)],targets[i:i+170])
            np.testing.assert_allclose(actual,expected,atol=.00001,rtol=0)
            self.assertEqual(count,stats["completed"])
            self.assertLessEqual(np.abs(np.diff(lots)).max(),5)
            self.assertEqual(lots[-1],0)
            self.assertEqual(len(ret),2040)

if __name__=="__main__":
    unittest.main()
