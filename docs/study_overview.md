# Study overview

## Question

A small electric UGV fleet shares a fixed number of charging ports across its depots. Should the ports be split evenly, or concentrated where more vehicles are based? The study tests whether the effect of evenly split ports on unserved ride requests depends on how the fleet is distributed over the depots.

## Design

The central experiment (W2 on the UTP campus network, repeated as W4 on the UM campus network) is a 2 × 2 factorial:

| Cell | Fleet per depot (low/mid/high role) | Ports per depot |
|---|---|---|
| `A` | 4 / 4 / 4 | 1 / 2 / 3 |
| `A_balanced` | 4 / 4 / 4 | 2 / 2 / 2 |
| `A_proportional` | 2 / 4 / 6 | 1 / 2 / 3 |
| `A_balanced_unequal_fleet` | 2 / 4 / 6 | 2 / 2 / 2 |

Depot roles: on UTP, sites P02, P08 and P16; on UM, sites UM:P05, UM:P02 and UM:P01, in that order. The cell names are the ones used in the frozen protocols and receipts.

Each cell is run under 3 demand scenarios (`nominal`, `academic`, `hostel`) and 2 dispatch rules (`greedy`, `hungarian`) on the same matched workload. One seed block is therefore 4 cells × 3 scenarios × 2 dispatchers = 24 runs. W2 and W4 each use 128 fresh seed blocks (3,072 runs).

Contrasts, in unserved requests per 100:

- equal-fleet effect of even ports: `A_balanced − A`
- unequal-fleet effect of even ports: `A_balanced_unequal_fleet − A_proportional`
- interaction: unequal-fleet effect − equal-fleet effect (the primary endpoint)

## Campaign sequence

| Campaign | Network | Purpose | Runs used for inference |
|---|---|---|---|
| W1 | UTP | Port balancing under four energy models and two demand levels | 9,216 |
| W2 | UTP | Fleet placement × port allocation factorial | 3,072 |
| W3 | UTP | Charger admission rule (first come vs lowest charge first) × port allocation | 3,072 |
| Stress | UTP | Prospective replication of an earlier site and port contrast, plus factorial steps | 3,840 |
| W4 | UM | Repeat of the W2 factorial on a second campus network | 3,072 (96 pilot runs excluded) |

Total fresh inferential runs: 22,272. Historical replay receipts (84) and technical fixtures are kept separate from inference. See `campaigns.md`.

## What the study does not show

The frozen W4 protocol says it directly: the comparison with UTP is secondary, "not proof of generality or causal network effects". The two networks differ in routing (UTP routes on an undirected graph, UM on a directed one), in site choice and in load. The demand scenarios are modelled proxies, and the energy settings are assumptions, not field measurements. Results describe these fixed designs in this simulator.
