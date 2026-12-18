#!/usr/bin/env python3
"""Build the machine-readable result tables from the frozen analysis outputs.

Reads only files under data/ and results/ and writes CSV files to results/tables/ (or to the
folder given with --out). Numbers are copied from the frozen outputs, or counted from the
frozen endpoint files; nothing is re-estimated here. scripts in verification/ recompute the
estimates independently and compare them with these tables.

Usage: python analysis/make_tables.py [--out DIR]
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(p):
    return json.loads((ROOT / p).read_text())


def write(out, name, rows):
    with open(out / name, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k: (repr(v) if isinstance(v, float) else v) for k, v in r.items()})


def sample_accounting():
    fam = defaultdict(lambda: [set(), 0])
    for r in load('data/w5/endpoint_table.json'):
        j = r['job']
        fam[(j['stage'], j['network'])][0].add(j['seed'])
        fam[(j['stage'], j['network'])][1] += 1
    for r in csv.DictReader(open(ROOT / 'data/t1d/endpoints.csv', newline='')):
        fam[('T1D', 'UTP')][0].add(int(r['seed']))
        fam[('T1D', 'UTP')][1] += 1
    for r in csv.DictReader(open(ROOT / 'data/w9/endpoints.csv', newline='')):
        fam[(r['stage'], r['network'])][0].add(int(r['seed']))
        fam[(r['stage'], r['network'])][1] += 1
    label = {'W5B': 'Experiment 1', 'W5CD': 'Experiment 2', 'W5E': 'Experiment 3', 'T1D': 'Directed routing',
             'CONF-A': 'Experiment 4', 'CONF-C': 'Experiment 5'}
    order = ['W5B', 'W5CD', 'W5E', 'T1D', 'CONF-A', 'CONF-C']
    rows, seeds = [], set()
    for st in order:
        for net in ('UTP', 'UM'):
            if (st, net) in fam:
                s, n = fam[(st, net)]
                seeds |= s
                rows.append(dict(experiment=label[st], campaign_stage=st, network=net, seeds=len(s),
                                 treatments_per_seed=n // len(s), episodes=n))
    rows.append(dict(experiment='Confirmatory total', campaign_stage='', network='', seeds=len(seeds),
                     treatments_per_seed='', episodes=sum(r['episodes'] for r in rows)))
    return rows


def w5_effects():
    a = load('results/w5/primary_analysis.json')
    names = [('W5B_mismatch', 'Experiment 1', 'Mismatch A (opposed minus aligned)', 'primary'),
             ('W5CD_SOC_moderation', 'Experiment 2', 'SOC moderation', 'primary'),
             ('W5CD_demand_moderation', 'Experiment 2', 'Demand moderation', 'primary'),
             ('W5E_policy_moderation', 'Experiment 3', 'Policy moderation', 'primary'),
             ('W5CD_joint_secondary', 'Experiment 2', 'Joint SOC-demand moderation', 'secondary')]
    rows = []
    for key, exp, label, role in names:
        for net in ('UTP', 'UM'):
            r = a[f'{key}|{net}']
            rows.append(dict(experiment=exp, contrast=label, role=role, network=net, n_seeds=r['n'],
                             family_size=r['family_size'], mean_pp=r['mean_pp'], sd_pp=r['sd_pp'], se_pp=r['se_pp'],
                             ci95_familywise_lower=r['ci95_familywise_pp'][0], ci95_familywise_upper=r['ci95_familywise_pp'][1]))
    return rows


def t1d():
    a = load('results/t1d/T1D_FROZEN_ANALYSIS.json')
    rows = []
    for key, label in (('A_D', 'Mismatch with directed routing'), ('dA', 'Routing interaction (directed minus undirected)')):
        r = a['primary'][key]
        rows.append(dict(estimate=label, role='primary', n_seeds=r['n'], mean_pp=r['mean_pp'], sd_pp=r['sd_pp'],
                         se_pp=r['se_pp'], interval_level=r['interval_level'], lower=r['interval_pp'][0],
                         upper=r['interval_pp'][1], classification=r['classification']))
    for key, label in (('A_U_fresh_seed_replication', 'Mismatch with undirected routing (fresh seeds)'),
                       ('routing_main_effect_mean_L', 'Routing main effect on unserved requests')):
        r = a['descriptive'][key]
        rows.append(dict(estimate=label, role='descriptive', n_seeds=r['n'], mean_pp=r['mean_pp'], sd_pp=r['sd_pp'],
                         se_pp=r['se_pp'], interval_level=r['interval_level'], lower=r['interval_pp'][0],
                         upper=r['interval_pp'][1], classification=''))
    return rows


def w9_energy_bands():
    a = load('results/w9/A.json')
    rec = load('results/w9/independent_recompute.json')
    rows = []
    for net in ('UTP', 'UM'):
        for model in ('E0', 'ESOGU'):
            labels = a['H_A4_location'][f'{net}|{model}']['grid_labels_by_soc']
            for soc, pt in sorted(a['points'][net][model].items(), key=lambda kv: int(kv[0])):
                A = pt['A']
                rows.append(dict(network=net, energy_model=model, soc_percent=int(soc) / 10,
                                 grid_point='/'.join(labels.get(soc, [])), n_seeds=A['n'], A_mean_pp=A['mean'],
                                 A_lower95=A['lower'], A_upper95=A['upper'], seeds_with_any_difference=pt['seed_event_count'],
                                 classification=pt['classification']))
    hyp = []
    for k, p in sorted(rec['H_A2_Holm_adjusted_p'].items()):
        net, model = k.split('|')
        g1 = [s for s, l in a['H_A4_location'][k]['grid_labels_by_soc'].items() if 'g1' in l][0]
        A = a['points'][net][model][g1]['A']
        hyp.append(dict(hypothesis='H-A2', condition=k, soc_percent=int(g1) / 10, estimate_pp=A['mean'], lower95=A['lower'],
                        upper95=A['upper'], holm_adjusted_p=p, supported=a['H_A2_Holm'][k]))
    for net, p in sorted(rec['H_A3_Holm_adjusted_p'].items()):
        r = a['H_A3_paired_intervals'][net]
        hyp.append(dict(hypothesis='H-A3', condition=net, soc_percent='shared point sD', estimate_pp=r['mean'],
                        lower95=r['lower'], upper95=r['upper'], holm_adjusted_p=p, supported=a['H_A3_Holm'][net]))
    return rows, hyp


def w9_ports():
    c = load('results/w9/C.json')
    rows = []
    for net in ('UTP', 'UM'):
        for cap in sorted(c[net]['curves'], key=int, reverse=True):
            cu = c[net]['curves'][cap]
            m, g1, g2 = cu['upper_tests']
            rows.append(dict(network=net, opposed_ports=int(cap), mean_D_pp=m['mean'], upper_bound_98_75=m['upper'],
                             margin_pp=cu['margin'][0], guard_1_upper=g1['upper'], guard_2_upper=g2['upper'],
                             guard_margin_pp=cu['margin'][1], certified_capacity=c[net]['certified_capacity'],
                             classification=c[net]['classification']))
    return rows


def w4_reproduction():
    h = load('results/w4/historical_W4_analysis.json')
    r = load('results/w4/W10_REPRODUCED_ANALYSIS.json')
    rows = []
    for key in ('primary_interaction', 'secondary_equal_fleet_balancing', 'secondary_unequal_fleet_balancing'):
        for src, d in (('historical W4 analysis', h), ('W4 computational reproduction', r)):
            x = d[key]
            rows.append(dict(contrast=key, source=src, n_seed_blocks=x['n'], estimate=x['estimate'], lower=x['lower'],
                             upper=x['upper'], confidence_level=x['confidence_level'], decision=x['decision']))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'results/tables'))
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    write(out, 'table_sample_accounting.csv', sample_accounting())
    write(out, 'table_w5_prespecified_effects.csv', w5_effects())
    write(out, 'table_t1d_directed_routing.csv', t1d())
    bands, hyp = w9_energy_bands()
    write(out, 'table_w9_energy_band_grid.csv', bands)
    write(out, 'table_w9_hypotheses.csv', hyp)
    write(out, 'table_w9_port_non_inferiority.csv', w9_ports())
    write(out, 'table_w4_reproduction.csv', w4_reproduction())
    print('tables written to', out)


if __name__ == '__main__':
    main()
