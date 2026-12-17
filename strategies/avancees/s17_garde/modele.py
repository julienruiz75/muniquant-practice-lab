"""S15 plus a high-confidence, hysteretic gate for the old calendar effect."""
from moteur import WARM, adjust

def predict(x,y,bank):
    return gate(x,bank["s15"])

def gate(x,primary,entry=.90,exit_level=.55):
    # The regime probabilities depend on previous closes and event identities,
    # never on the day's high/low. Require strong evidence to re-enter.
    enabled=False
    out=primary.copy()
    for i in range(WARM,len(x)):
        p=x.proba.iat[i]
        if p>=entry:
            enabled=True
        elif p<exit_level:
            enabled=False
        if enabled and x.regime.iat[i]:
            intensity=min(1.,(p-exit_level)/(entry-exit_level))
            out[i]=adjust((1-intensity)*out[i]+intensity*x.regime.iat[i]/60)
    return out
