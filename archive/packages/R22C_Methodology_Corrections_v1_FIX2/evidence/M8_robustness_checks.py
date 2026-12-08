"""M8 robustness checks for the six frozen seed-level contrasts (exploratory, no simulation).

Usage:
    python M8_robustness_checks.py <path/to/R19 results/seed_contrasts.csv> [output.csv]

Input: the R19 seed_contrasts.csv (one row per network x seed_index, with columns
network, seed_index, equal_fleet, unequal_fleet, interaction), unserved per 100 requests.

For each network and contrast the script reports, at the frozen interval level:
  - the paired-t interval (to compare with the frozen analysis),
  - a percentile bootstrap interval over seeds (20,000 resamples, fixed seed),
  - a two-sided sign-flip permutation p-value (20,000 random sign vectors, fixed seed),
  - the Wilcoxon signed-rank p-value,
  - counts of positive, negative and zero seed contrasts.
These checks are robustness descriptions for the supplement. They do not replace
the frozen intervals or decisions.
"""
import sys
import numpy as np
import pandas as pd
from scipy import stats

LEVELS = {
    ("UTP", "equal_fleet"): 0.9875, ("UTP", "unequal_fleet"): 0.9875, ("UTP", "interaction"): 0.95,
    ("UM", "equal_fleet"): 0.975, ("UM", "unequal_fleet"): 0.975, ("UM", "interaction"): 0.95,
}
B = 20000
RNG_SEED = 20261207


def main(path, out=None):
    sc = pd.read_csv(path)
    rng = np.random.default_rng(RNG_SEED)
    rows = []
    for (net, c), lev in LEVELS.items():
        x = sc.loc[sc.network == net, c].to_numpy(dtype=float)
        n = len(x)
        m, s = x.mean(), x.std(ddof=1)
        h = stats.t.ppf(1 - (1 - lev) / 2, n - 1) * s / np.sqrt(n)
        boot = rng.choice(x, size=(B, n), replace=True).mean(axis=1)
        a = (1 - lev) / 2
        flips = rng.choice([-1.0, 1.0], size=(B, n))
        p_perm = ((np.abs((flips * x).mean(axis=1)) >= abs(m)).sum() + 1) / (B + 1)
        rows.append(dict(
            network=net, contrast=c, level=lev, n=n, mean=m,
            t_lower=m - h, t_upper=m + h,
            boot_lower=np.quantile(boot, a), boot_upper=np.quantile(boot, 1 - a),
            signflip_p=p_perm, wilcoxon_p=stats.wilcoxon(x, zero_method="wilcox").pvalue,
            positive=int((x > 1e-12).sum()), negative=int((x < -1e-12).sum()),
            zero=int((np.abs(x) <= 1e-12).sum()),
        ))
    res = pd.DataFrame(rows)
    if out:
        res.to_csv(out, index=False)
    print(res.to_string(index=False, float_format=lambda v: "%.4g" % v))
    return res


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
