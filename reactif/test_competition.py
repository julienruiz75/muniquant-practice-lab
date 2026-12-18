"""Tests unitaires, contrôles indépendant des chemins et perturbation du futur."""
import unittest
import numpy as np
from moteur import CAPITAL,PRACTICE,design,LENGTH
from competition import Exchange,evaluate,sharpe,points,qualifier,field_bounds
from donnees import audit,predictors
from modeles import prepare,candidates
from etude import uncertainty,choose

class Regles(unittest.TestCase):
    def test_exemples_guide_page3(self):
        self.assertEqual(points(1.5,12,-2,3),70.30)
        self.assertEqual(points(2.5,4,-2,3),45.05)
        self.assertEqual(points(12,7,-4,8),87.5)
        self.assertEqual(points(-12,10,-4,8),1)
        self.assertEqual(points(0,0,-1,2),0)
        self.assertEqual(points(7,8,2,2),50)
        self.assertEqual(points(12,8,-12,15),100)
        self.assertEqual(points(0,8,-20,12),50.5)

    def test_equipe_eligible(self):
        self.assertEqual(field_bounds([(11,9,True),(-6,4,True),(2,8,True),(-9,12,False)]),(2,10))
        self.assertEqual(field_bounds([(11,2,True),(-6,4,True),(1,0,True)]),(-6,10))
        self.assertEqual(qualifier([(100,1)]*11+[(50,2)]*3),(1100,11))

    def test_sharpe_avec_heures_plates(self):
        r=np.array([.01,0,-.005,0,0,.002])
        expected=r.mean()/r.std(ddof=1)*np.sqrt(252*12)
        self.assertAlmostEqual(float(sharpe(r)),expected)
        self.assertEqual(sharpe([0,0]),0)

    def test_conflit_22_reproduit(self):
        # Aucune position du bot après le rejet. Nouveau calcul à l'étape suivante.
        x=[1700]*5
        a,_,_,net,bot,e=evaluate(x,x,[0,2,2,0,0],manual={1:[5]*4,3:[-5]})
        self.assertEqual(e.rejects[0],(1,"bot",2,"position"))
        self.assertEqual(net[1],20)
        self.assertTrue((bot==0).all())
        self.assertEqual(a['trades'],1)
        self.assertEqual(a['rejets'],2)  # 2e tentative dans la même seconde bloquée par débit

    def test_cible_manuelle_apres_rejet(self):
        x=[2200]*8
        _,_,_,net,bot,e=evaluate(x,x,[0,0,2,2,2,2,0,0],manual={1:20,5:0})
        self.assertEqual(net[1],15)
        self.assertEqual(bot[2],2)
        self.assertEqual(net[5],2)
        self.assertEqual(e.owner["manuel"],0)
        self.assertEqual(e.rejects[0][-1],"capital")

    def test_capital_et_reduction(self):
        e=Exchange()
        self.assertFalse(e.order(1,10000,5))
        self.assertEqual(e.rejects[0][-1],"capital")
        self.assertTrue(e.order(2,10000,3))
        self.assertTrue(e.order(3,10000,-1))
        self.assertFalse(e.order(4,10000,-6))
        self.assertEqual(e.pos,2)
        self.assertEqual(e.rejects[-1][-1],"clip")

    def test_debit_partage(self):
        e=Exchange()
        for i in range(5):
            self.assertTrue(e.order(1,1500,1,"manuel"))
        self.assertFalse(e.order(2,1500,1))
        self.assertTrue(e.order(3,1500,1))
        self.assertEqual(e.rejects[0][-1],"debit")

    def test_trade_net_inversion_et_duree(self):
        e=Exchange()
        for k,q in [(1,2),(1,-2),(2,2),(2,1),(3,-1),(4,-4),(5,2)]:
            e.order(k,1500,q)
        self.assertEqual(e.trades,2)
        self.assertEqual(e.pos,0)

    def test_frais_bord_a_bord(self):
        x=[2000]*4
        stats,r,eq,net,_,e=evaluate(x,x,[2,2,-2,-2])
        np.testing.assert_array_equal(net,[0,2,-2,-2])
        np.testing.assert_allclose(eq,[1e6,999975,999925,999925,999900])
        self.assertEqual(stats["trades"],2)
        self.assertEqual(e.fills[-1][1],"liquidation")
        self.assertAlmostEqual(e.fees,100)

    def test_retard_pas_de_profit_anterieur(self):
        x=[100,110,120,125]
        y=[110,120,125,124]
        _,_,eq,net,_,_=evaluate(x,y,[2,1,1,0],fee=0,lag=1)
        np.testing.assert_array_equal(net,[0,0,1,1])
        self.assertAlmostEqual(eq[-1]-CAPITAL,100)

    def test_arret_irreversible(self):
        st,_,eq,pos,_,_=evaluate([2000,2000,900,2000],[2000,900,2000,2000],[0,2,2,2])
        self.assertTrue(st["arret"])
        np.testing.assert_array_equal(pos,[0,2,0,0])

    def test_comptabilite_aleatoire(self):
        rng=np.random.default_rng(42)
        for _ in range(30):
            p=rng.uniform(1400,2400,size=301)
            q=rng.integers(-2,3,size=300)
            _,_,eq,net,_,e=evaluate(p[:-1],p[1:],q)
            self.assertAlmostEqual(eq[-1],CAPITAL+25*np.dot(net,np.diff(p))-e.fees,places=5)

    def test_bootstrap_paire_identique(self):
        g=np.random.default_rng(2026)
        a=g.normal(0,.01,size=(3,LENGTH))
        res=uncertainty({"A":a,"B":a},"A",rep=80)
        np.testing.assert_allclose(res[["bas95","haut95","bas_sim","haut_sim"]],0,atol=1e-10)

    def test_selection_uniquement_sur_passe(self):
        def row(sr,trades):
            return {k:dict(sr_borne=sr,trades=trades) for k in ("normal","stress")}
        history=[dict(a=row(8,7),b=row(2,12),mix_ohlc=row(10,30))]*2
        self.assertEqual(choose(history),"b")
        self.assertEqual(choose(history[:1]),"jour")

class Causalite(unittest.TestCase):
    def test_mutation_prix_volume_annonces_et_spread(self):
        h,b,_=audit(PRACTICE)
        split=206*12
        h=h.iloc[:split+LENGTH].copy()
        cut=split+91*12+4
        def replay(g,headlines):
            X,_=design(g,headlines)
            inputs=predictors(g,headlines,X)
            prior=prepare(g,headlines,X,inputs,True)
            return candidates(g,X,inputs,prior,split)
        before,features=replay(h,b)
        # La bougie cut n'est pas encore clôturée à son ouverture.
        h.loc[cut:,["close","low","high","volume_lots","avg_spread_usd"]]*=2
        h.loc[cut+1:,"open"]*=2
        remaining={k:v for k,v in b.items() if k<=h.timestamp.iloc[cut]}
        after,changed=replay(h,remaining)
        for group,other in [(before,after),(features,changed)]:
            for k,arr in group.items():
                np.testing.assert_allclose(arr[:cut-split+1],other[k][:cut-split+1],rtol=0,atol=1e-9,err_msg=k)
        self.assertFalse(np.allclose(features["dma_bp"],changed["dma_bp"]))

if __name__=="__main__":
    unittest.main()
