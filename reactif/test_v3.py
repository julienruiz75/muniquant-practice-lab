"""Client HTTP officiel sur un transport local, aucune socket ouverte."""
from pathlib import Path
import copy
import json
import unittest
from unittest.mock import Mock
import httpx
import numpy as np
from moteur import PRACTICE,ROOT,LENGTH,following
from donnees import audit
from competition import Exchange,evaluate
from v3 import learn,plan,VARIANTS,decision
from pilote_v3 import Client,Broker,Runner,run,checked_mode
from validation_v3 import select,roundtrips

class Serveur:
    def __init__(self):
        self.x=Exchange()
        self.tick=dict(step=0,mid=1700.,qualifier=dict(session=3,bar="2026-12-16 08:00"))
        self.ids=set()
        self.fail=None
        self.actions=0
        self.key=True
        self.delay=0

    def http(self,request):
        k=self.tick["step"]+1
        p=self.tick["mid"]
        if request.url.path=="/account":
            d=dict(position=self.x.pos,equity=self.x.value(p),position_limit=20,max_clip=5,
                   risk=dict(room_buy=20-self.x.pos,room_sell=20+self.x.pos,
                             gross_limit_value=self.x.value(p),risk_locked=False))
            if self.key:
                d['bot']=dict(position=self.x.owner["bot"],active=True,id=7)
            return httpx.Response(200,json=d)
        if request.url.path=="/market":
            return httpx.Response(200,json=dict(self.tick,state="running",step=k-1+self.delay))
        if (request.method,request.url.path)!=("POST","/orders"):
            raise AssertionError(request.url.path)
        orders=json.loads(request.content)
        assert orders['request_id'] not in self.ids
        self.ids.add(orders['request_id'])
        self.actions+=1
        if self.fail in (422,429):
            return httpx.Response(self.fail,json={"detail":"refus"})
        qty=orders["qty"]
        assert orders['type']=="market"
        ok=self.x.order(k,p,qty if orders["side"]=="buy" else -qty)
        if self.fail=="timeout":
            raise httpx.ReadTimeout("réponse perdue après exécution",request=request)
        if not ok:
            return httpx.Response(422,json={"detail":"limite"})
        return httpx.Response(200,json=dict(filled=qty if self.fail!="partial" else 0,resting=0,fills=[]))

    def client(self):
        if Client is None:
            raise unittest.SkipTest("Client officiel facultatif absent")
        url="https://simulation.invalid"
        return Client(url,"local",retries=0,http=httpx.Client(base_url=url,transport=httpx.MockTransport(self.http)))

class Execution(unittest.TestCase):
    def setUp(self):
        self.server=Serveur()
        self.client=self.server.client()
        self.addCleanup(self.client.http.close)
        self.broker=Broker(self.client,3)
        self.logs=[]

    def apply(self,k,qty):
        self.server.tick["step"]=k
        return self.broker.apply(self.server.tick,qty,self.logs.append)

    def test_refus_422(self):
        self.server.fail=422
        self.assertIn("422",self.apply(0,2))
        self.assertEqual(self.broker.actual,0)
        self.server.fail=None
        self.assertEqual(self.apply(1,2),"temporisation")
        self.assertEqual(self.apply(2,2),"exécuté")
        self.assertEqual(self.server.actions,2)

    def test_inversion_et_frais_par_trade(self):
        x=Exchange()
        x.order(1,2000,2)
        x.order(2,2010,-3)
        x.order(3,2020,1)
        trades=roundtrips(x)
        self.assertEqual([r["sens"] for r in trades],["long","short"])
        self.assertAlmostEqual(trades[0]["pnl_usd"],500-(2000+2010)*2*25*.00025)
        self.assertAlmostEqual(trades[1]["pnl_usd"],-250-(2010+2020)*25*.00025)

    def test_debit_429(self):
        self.server.fail=429
        self.assertIn("429",self.apply(0,-2))
        self.assertEqual(self.apply(1,-2),"temporisation")
        self.assertEqual(self.server.actions,1)

    def test_deja_20(self):
        for i in range(4):
            self.server.x.order(0,1700,5,"manuel")
        self.assertEqual(self.apply(1,2),"priorité équipe")
        self.assertEqual(self.server.actions,0)

    def test_equipe_ne_pas_effacer_ses_lots(self):
        self.apply(0,-2)
        self.server.x.order(1,1700,4,"manuel")
        self.apply(2,2)
        self.assertEqual(self.server.x.pos,4)
        self.assertEqual(self.broker.actual,0)

    def test_double_et_perime(self):
        self.server.delay=1
        self.assertEqual(self.apply(1,2),"signal expiré")
        self.server.delay=0
        self.apply(1,2)
        self.assertEqual(self.server.actions,0)
        self.apply(2,2)
        self.apply(2,-2)
        self.assertEqual(self.server.actions,1)

    def test_timeout_rempli(self):
        self.server.fail="timeout"
        self.apply(1,2)
        self.assertTrue(self.broker.frozen)
        self.assertEqual(self.server.x.pos,2)
        self.apply(6,2)
        self.assertEqual(self.server.actions,1)

    def test_incomplet(self):
        self.server.fail="partial"
        self.apply(1,2)
        self.assertTrue(self.broker.frozen)

    def test_cle_personnelle_refusee(self):
        self.server.key=False
        with self.assertRaises(ValueError):
            Broker(self.client,3)

    def test_recovered(self):
        self.server.tick["recovered"]=True
        self.apply(3,-2)
        self.assertEqual(self.server.actions,0)

    def test_changement_session(self):
        self.server.tick["qualifier"]["session"]=4
        self.apply(3,-2)
        self.assertEqual(self.server.actions,0)

class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h,cls.b,cls.meta=audit(PRACTICE)
        cls.test=h.tail(LENGTH)
        cls.state,_=learn(h.iloc[:-LENGTH],cls.b,False)
        model=copy.deepcopy(cls.state)
        cls.views=[]
        for r in cls.test.itertuples(index=False):
            cls.views.append(model.open(r.timestamp,r.open,cls.b.get(r.timestamp,())))
            model.close(r.close,r.volume_lots)

    def test_manifest(self):
        with self.assertRaises(ValueError):
            checked_mode(dict(hashes={}),ROOT/"resultats/v3","auto")
        self.assertIn(checked_mode(self.meta,ROOT/"resultats/v3","auto"),VARIANTS)

    def test_agit_selon_choc(self):
        d=dict(self.views[10],hour=5,vol_ratio=1.,pulse_bp=20.,common_bp=0.,price_bp=0.)
        self.assertGreater(decision(d,0,"consensus_intra",40)[0],0)
        self.assertLess(decision(dict(d,pulse_bp=-20.),0,"consensus_intra",40)[0],0)
        self.assertEqual(decision(dict(d,vol_ratio=2.3),2,"consensus_intra",40)[0],0)

    def test_annonces_futures_ignorees(self):
        stamp=self.state.expected
        a=copy.deepcopy(self.state)
        x=a.open(stamp,a.prev,self.b[stamp])
        b=copy.deepcopy(self.state)
        changed=[dict(self.b[stamp][0],timestamp=following(stamp))]
        y=b.open(stamp,b.prev,self.b[stamp]+changed+self.b[following(stamp)])
        self.assertEqual(x,y)

    def test_selection_rejette_activite_insuffisante(self):
        period={m:{"normal":{"trades":7,"sr_borne":5}} for m in VARIANTS}
        self.assertEqual(select([period,period])[0],"cash")

    def test_rejeu_avec_ordres_et_client(self):
        for mode in ("consensus","consensus_intra"):
            server=Serveur()
            client=server.client()
            self.addCleanup(client.http.close)
            broker=Broker(client,3)
            agent=Runner(copy.deepcopy(self.state),mode,3)
            def seq():
                yield dict(type="snapshot",state="ready",step=-1,news=self.b[agent.start])
                for i,r in enumerate(self.test.itertuples(index=False)):
                    stamp=r.timestamp
                    nxt=following(stamp)
                    server.tick=dict(type="tick",step=i,mid=r.close,volume=r.volume_lots,news=self.b[nxt],
                                     qualifier=dict(bar=stamp,next_bar=nxt,session=3))
                    if i==LENGTH-1 and server.x.pos:
                        server.x.order(LENGTH,r.close,-server.x.pos,"liquidation",True)
                    yield server.tick
                    eq.append(server.x.value(r.close))
            client.stream=Mock(return_value=seq())
            records=[]
            eq=[]
            monitor=Mock()
            monitor.account.return_value={"position":0,"pnl":0,"key":"NEVER_LOG","history":[]}
            monitor.request.return_value={"bots":[{"id":7,"key":"NEVER_LOG"}],"manual":{"pnl":0}}
            run(client,agent,records.append,broker,quiet=True,monitor=monitor)
            self.assertTrue(any(r["type"]=="account" for r in records))
            self.assertNotIn("NEVER_LOG",json.dumps(records))
            # Le consommateur s'arrête dès le dernier tick. La clôture forcée
            # est effectuée par le serveur avant ce dernier envoi.
            eq.append(server.x.cash)
            data=[r for r in records if r["type"]=="tick"]
            self.assertEqual(len(data),LENGTH)
            self.assertTrue(records[-1]["complete"])
            self.assertFalse(broker.frozen)
            json.dumps(records,allow_nan=False)
            plan0=plan(self.views,mode)
            stats,_,reference,net,_,book=evaluate(self.test.open,self.test.close,plan0)
            np.testing.assert_allclose(eq,reference[1:],rtol=0,atol=.00001)
            np.testing.assert_allclose([r["equity"] for r in data],reference[1:],rtol=0,atol=.00001)
            self.assertEqual(book.fills,server.x.fills)
            self.assertEqual(agent.paper.trades,stats['trades'])
            self.assertGreater(server.actions,8)
            print("HTTP simulé",mode,server.actions,"ordres, capital",round(server.x.cash,2))
