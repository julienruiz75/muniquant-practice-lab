import numpy as np
from marche import dynamic_size

def predict(x, y, previous):
    # Time-varying betas. Event coefficients move faster than price and inventory.
    matrix = np.column_stack([x.core/2, x.z.clip(-2,2), x.thu, x.Thu, x.fri, x.Fri])
    beta = np.zeros(6)
    cov = np.diag(np.array([25.,18.,95.,45.,95.,45.])**2)
    noise = np.diag(np.array([.7,.45,6.,2.,6.,2.])**2)
    persistence = np.array([.999,.999,.995,.995,.995,.995])
    result = np.zeros(len(y))
    for i, row in enumerate(matrix):
        beta *= persistence
        cov = persistence[:,None]*cov*persistence[None,:]+noise
        result[i] = beta@row
        u = cov@row
        variance = row@u + x.vol.iat[i]**2
        innovation = np.clip(y[i]-result[i], -2.5*np.sqrt(variance), 2.5*np.sqrt(variance))
        beta += u*innovation/variance
        cov -= np.outer(u,u)/variance
    return dynamic_size(x,result)
