"""V4 — tests du routeur, du registre de frais et du parcours HTTP simulé."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
import numpy as np
import pandas as pd
from moteur import LENGTH,PRACTICE,following
from donnees import audit
from test_v3 import Serveur
from pilote_v3 import Broker,run
from competition import evaluate
from desk.bot import Desk,verify,local_lock
from desk.experts import fit_live,historical,fold
from desk.allocation import sleeves,decide,ELIGIBLE,PAIRS,trajectory
from desk.study import select,PATH
from desk.exchange import compare,jitter,separate

class Couplage(unittest.TestCase):
    def test_import_ne_lance_rien(self):
        from zipfile import ZipFile
        from desk.prepare import ingest,NAMES
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            source=root/"jeu.zip"
            with ZipFile(source,"w") as z:
                for n in NAMES:
                    z.writestr("jeu/"+n,n)
                z.writestr("../programme.py","erreur")
            data,_=ingest(source,root/"import")
            self.assertEqual(set(p.name for p in data.iterdir()),set(NAMES))
            self.assertFalse((root/"programme.py").exists())
            with ZipFile(source,"a") as z:
                z.writestr("news.csv","second")
            with self.assertRaises(ValueError):
                ingest(source,root/"import")

    def test_choc_adaptatif(self):
        row=dict(hour=0,mid=1800.,vol_ratio=1.,sigma_day=120.,tilt=1.,effect_bp=30.,specialist=False,
                 pulse_bp=0.,impulse_news_bp=0.)
        self.assertEqual(decide(row,0,"adaptatif",3)[0],2)
        self.assertEqual(decide(dict(row,hour=3,vol_ratio=2.3),2,"adaptatif_intra",2)[0],0)
        self.assertEqual(decide(dict(row,hour=3,pulse_bp=-10,impulse_news_bp=-12),2,"adaptatif_intra",2)[0],1)
        self.assertEqual(decide(dict(row,tilt=-1.,effect_bp=-30.),0,"adaptatif",3)[0],-2)

    def test_flux_opposes(self):
        x=np.full(5,2000.)
        orders=np.array([[0,0],[1,-1],[1,-1],[-1,1],[0,0]])
        net=evaluate(x,x,orders.sum(axis=1))
        s,_,d=compare(x,x,orders,2.5,0,net)
        self.assertAlmostEqual(d["saved_fees"],100)
        self.assertEqual(net[0]['fills'],0)
        self.assertEqual(s["fills"],6)
        self.assertEqual(d["same_hours"],5)
        self.assertEqual(s["trades"],0)

    def test_comptabilite_par_ordre(self):
        rng=np.random.default_rng(128)
        for k in range(12):
            p=1800+np.cumsum(rng.normal(0,5,121))
            orders=rng.integers(-1,2,(120,2))
            orders[0]=0
            united=evaluate(p[:-1],p[1:],orders.sum(axis=1),5.,k%3)
            separate_result,returns,d=compare(p[:-1],p[1:],orders,5.,k%3,united)
            self.assertEqual(d["same_hours"],120)
            self.assertGreaterEqual(d["saved_fees"],-1e-6)
            self.assertEqual(separate_result["rejets"],0)

    def test_instant_differents_compteurs(self):
        x=np.full(6,2000.)
        orders=np.array([[0,0],[1,0],[0,1],[0,1],[0,0],[0,0]])
        # Le premier émetteur revient à zéro, le deuxième rouvre. Même trajet net.
        first=separate(x,x,orders,2.5,0)[0]
        last=separate(x,x,orders,2.5,0,True)[0]
        self.assertEqual((first["trades"],last["trades"]),(2,1))
        self.assertAlmostEqual(first["net_pct"],last["net_pct"])

    def test_jitter_vs_ledger(self):
        rng=np.random.default_rng(42)
        p=1800+np.cumsum(rng.normal(0,10,321))
        t=rng.integers(-2,3,len(p)-1)
        t[0]=0
        mask=rng.random((8,len(t)))<.10
        fee=np.linspace(2.5,5,len(mask))
        sr,ret,dd=jitter(p[:-1],p[1:],t,mask,fee)
        for i in range(len(mask)):
            q=t.copy()
            for k in range(1,len(q)):
                if mask[i,k]:
                    q[k]=q[k-1]
            stats=evaluate(p[:-1],p[1:],q,fee[i])[0]
            np.testing.assert_allclose([sr[i],ret[i],dd[i]],[stats[k] for k in ("sr","net_pct","dd_pct")],atol=1.e-7)

    def test_interdiction_double_pilote(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name)
            with local_lock(folder):
                with self.assertRaises(ValueError):
                    with local_lock(folder):
                        pass
            with local_lock(folder):
                pass

    def test_deux_budgets(self):
        s=dict(hour=0,mid=1800.,calendar_bp=22.,anchor_bp=-15.,vol_ratio=1.)
        self.assertEqual(sleeves(s,"duo"),(1,-1))
        self.assertEqual(decide(s,1,"duo",100)[0],0)
        self.assertEqual(decide(dict(s,anchor_bp=25.),0,"duo",100)[0],2)
        self.assertEqual(decide(dict(s,anchor_bp=25.,mid=5000.),0,"duo",100)[0],0)

    def test_selecteur_inactif(self):
        hist=[{m:{"normal":{"trades":0,"sr_borne":0}} for m in ELIGIBLE}]*2
        for st in hist[0].values():
            for case in ("cout","retard","stress"):
                st[case]=st["normal"]
        self.assertEqual(select(hist)[0],"cash")

    def test_manifest(self):
        with self.assertRaises(ValueError):
            verify(dict(hashes={}),PATH,"auto")

class V4Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h,cls.b,cls.meta=audit(PRACTICE)
        cls.h=h.tail(LENGTH)
        cls.model=fit_live(h.iloc[:-LENGTH],cls.b)
        cls.ref=pd.read_csv(PATH/"bloc_08.csv.gz")

    def test_perturbation_futur(self):
        # Réapprendre sur un petit échantillon puis multiplier les clôtures futures.
        h,b,_=audit(PRACTICE)
        h=h.iloc[:2400].copy()
        _,rows,X,y=historical(h,b)
        stop=1800
        before=fold(rows,X,y,stop,len(h))
        y[stop//12:]*=50
        X[stop//12+4:]*=-3
        after=fold(rows,X,y,stop,len(h))
        for mode in ELIGIBLE:
            np.testing.assert_array_equal(trajectory(before,mode)[:48],trajectory(after,mode)[:48])

    def test_admission_et_replay_integral(self):
        policy=verify(self.meta,PATH,"auto")
        self.assertIn(policy,ELIGIBLE)
        server=Serveur()
        client=server.client()
        self.addCleanup(client.http.close)
        broker=Broker(client,3)
        agent=Desk(copy.deepcopy(self.model),policy,3)
        def messages():
            yield dict(type="snapshot",state="ready",step=-1,news=self.b[agent.start])
            for i,r in enumerate(self.h.itertuples(index=False)):
                stamp=r.timestamp
                nxt=following(stamp)
                server.tick=dict(type="tick",step=i,mid=r.close,volume=r.volume_lots,news=self.b[nxt],
                                 qualifier=dict(bar=stamp,next_bar=nxt,session=3))
                if i==LENGTH-1 and server.x.pos:
                    server.x.order(LENGTH,r.close,-server.x.pos,"liquidation",True)
                yield server.tick
                self.assertAlmostEqual(server.x.value(r.close),self.ref[policy+"_capital"][i],places=5)
        client.stream=Mock(return_value=messages())
        logs=[]
        run(client,agent,logs.append,broker,quiet=True)
        self.assertFalse(broker.frozen)
        self.assertEqual(server.x.rejects,[])
        self.assertAlmostEqual(server.x.cash,self.ref[policy+"_capital"].iloc[-1],places=5)
        self.assertNotIn("X-API-Key",json.dumps(logs,allow_nan=False))
        ticks=[e for e in logs if e["type"]=="tick"]
        self.assertEqual(len(ticks),LENGTH)
        for m in ELIGIBLE:
            bal=[tick["temoins"][m][1] for tick in ticks]
            np.testing.assert_allclose(bal,self.ref[m+"_capital"],atol=.00006,rtol=0,err_msg=m)
            lots=[0]+[tick["temoins"][m][0] for tick in ticks[:-1]]
            np.testing.assert_array_equal(lots,self.ref[m+"_lots"],err_msg=m)
        print("V4 •",len(agent.shadow),"témoins |",server.actions,"ordres HTTP simulés |",round(server.x.cash,2),
              "USD | calcul p99",round(np.percentile(agent.timing,99),3),"ms")

if __name__=="__main__":
    unittest.main()
