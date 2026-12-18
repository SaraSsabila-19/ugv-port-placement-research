"""Single-level vs fixed-sequence certification planning; assumed cross-capacity covariance."""
import numpy as np,json
from scipy.stats import t,nct
from pathlib import Path

def run(inputs,replicates=20000):
    out=[];rng=np.random.default_rng(20261213)
    for net,key in [('UTP','T1D|UTP_directed|3blocks_greedy'),('UM','Exp1|UM|3blocks_greedy')]:
      x=inputs[key];s1,s2,r=x['dplus_sd'],x['dminus_sd'],x['rho']; cov=np.array([[s1*s1,r*s1*s2],[r*s1*s2,s2*s2]]);assert abs(np.sqrt(cov.sum()/4)-x['A_sd'])<1e-10
      for n in (24,32):
       for scale in (1.,1.25):
        for rho in (0.,.5,.9):
         # synthetic declining residual patterns, not forecasts; plateau scenario for sequence sensitivity
         for label,mu in [('zero_all',[0]*7),('residual_quarter',[.25]*7),('declining',[2.5,1.5,.8,.4,.2,0,0])]:
          C=np.kron(rho**np.abs(np.arange(7)[:,None]-np.arange(7)),cov*scale**2)
          g=rng.standard_normal((replicates,n,14))@np.linalg.cholesky(C).T;g=g.reshape(replicates,n,7,2)+np.array(mu)[None,None,:,None]
          av=g.mean(3);crit=t.ppf(.9875,n-1); up=av.mean(1)+crit*np.maximum(av.std(1,ddof=1),100/450)/np.sqrt(n);uo=g.mean(1)+crit*np.maximum(g.std(1,ddof=1),100/450)/np.sqrt(n)
          primary=up<.5;guard=(uo<1.).all(2);j=primary&guard;seq=np.logical_and.accumulate(j[:,::-1],axis=1)[:,::-1]
          out.append(dict(network=net,n=n,sd_scale=scale,capacity_rho=rho,scenario=label,mean_residual_pp=mu,orientation_covariance=(cov*scale**2).tolist(),implied_A_sd=float(np.sqrt(cov.sum()/4)*scale),primary_only_at12=float(primary[:,-1].mean()),guard_only_at12=float(guard[:,-1].mean()),joint_at12=float(j[:,-1].mean()),sequence_power_6_to12=seq.mean(0).tolist(),marginal_joint_by_capacity=j.mean(0).tolist(),mc_replicates=replicates))
    return out
if __name__=='__main__':
    import sys
    i=json.loads(Path(sys.argv[1]).read_text())['inputs'];Path(sys.argv[2]).write_text(json.dumps(run(i),indent=2)+'\n')
