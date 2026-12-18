
"""Independent B5 route-reconstruction audit.

No simulator import or execution.

Uses recorded completed-leg endpoints and distances.
Reports minimum and maximum wrong-way exposure over
equal-length shortest paths.

This is an endpoint-based reconstruction, not a
recording of the actual operational node sequence.
"""

import csv
import io
import math
import hashlib
from collections import defaultdict
from pathlib import Path

import networkx as nx
import osmnx as ox

PATH_TOL_M = 1e-9
DISTANCE_TOL_M = 1e-6

def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def simple_graph(graph):
    result = nx.DiGraph() if graph.is_directed() else nx.Graph()
    result.add_nodes_from(graph.nodes)

    for u, v, data in graph.edges(data=True):
        length = float(data["length"])

        need(math.isfinite(length) and length > 0,
             "Invalid road length")

        if not result.has_edge(u, v):
            result.add_edge(u, v, length=length)
        else:
            result[u][v]["length"] = min(
                result[u][v]["length"], length
            )

    return result

class DirectionAuditor:

    def __init__(self, directed, undirected):
        need(directed.is_directed(), "Directed graph required")
        need(not undirected.is_directed(), "Undirected graph required")
        need(set(directed) == set(undirected), "Node identity")

        self.directed = simple_graph(directed)
        self.undirected = simple_graph(undirected)

        self.cache = {}

    @classmethod
    def from_graphml(cls, path, expected_sha256):
        raw = Path(path).read_bytes()

        need(
            hashlib.sha256(raw).hexdigest() == expected_sha256,
            "Graph fingerprint mismatch"
        )

        d = ox.load_graphml(
            graphml_str=raw.decode("utf-8-sig")
        )

        u = ox.convert.to_undirected(d)

        return cls(d, u)

    def source_metrics(self, source, mode):
        need(mode in ("directed", "undirected"),
             "Unknown routing condition")

        key = (mode, source)

        if key in self.cache:
            return self.cache[key]

        g = self.directed if mode == "directed" else self.undirected

        need(source in g, "Unknown source node")

        distance = nx.single_source_dijkstra_path_length(
            g, source, weight="length"
        )

        minimum = {source: 0.0}
        maximum = {source: 0.0}

        # Positive edge lengths make shortest-path
        # predecessors acyclic in increasing-distance order.
        for v in sorted(distance, key=lambda n: distance[n]):
            if v == source:
                continue

            incoming = (
                g.predecessors(v)
                if g.is_directed()
                else g.neighbors(v)
            )

            low, high = [], []

            for u in incoming:
                if u not in minimum:
                    continue

                length = g[u][v]["length"]

                if not math.isclose(
                    distance[u] + length,
                    distance[v],
                    rel_tol=0,
                    abs_tol=PATH_TOL_M
                ):
                    continue

                wrong = (
                    0.0 if self.directed.has_edge(u, v)
                    else length
                )

                low.append(minimum[u] + wrong)
                high.append(maximum[u] + wrong)

            need(bool(low), "No shortest-path predecessor")

            minimum[v] = min(low)
            maximum[v] = max(high)

        result = (distance, minimum, maximum)
        self.cache[key] = result

        return result

    def route(self, source, target, mode):
        d, low, high = self.source_metrics(source, mode)

        need(target in d, "Missing reconstructed route")

        return d[target], low[target], high[target]

    def audit_rows(self, rows, mode):
        distances = []
        wrong_min = []
        wrong_max = []

        legs = 0
        affected_every = 0
        affected_any = 0
        ambiguous = 0
        max_error = 0.0
        row_count = 0

        for row in rows:
            source = int(row["start_node"])
            target = int(row["end_node"])
            count = int(row["count"])
            recorded = float(row["distance_m"])

            need(count > 0, "Nonpositive leg count")
            need(math.isfinite(recorded) and recorded >= 0,
                 "Invalid recorded distance")

            length, minimum, maximum = self.route(
                source, target, mode
            )

            error = abs(recorded / count - length)

            need(
                error <= DISTANCE_TOL_M,
                f"Recorded length mismatch: {source}->{target}, "
                f"error={error}"
            )

            need(
                minimum >= 0 and maximum >= minimum
                and maximum <= length + DISTANCE_TOL_M,
                "Invalid wrong-way distance bounds"
            )

            distances.append(recorded)
            wrong_min.append(minimum * count)
            wrong_max.append(maximum * count)

            legs += count
            row_count += 1
            affected_every += count if minimum > 0 else 0
            affected_any += count if maximum > 0 else 0

            if not math.isclose(
                minimum, maximum,
                rel_tol=0, abs_tol=PATH_TOL_M
            ):
                ambiguous += count

            max_error = max(max_error, error)

        total = math.fsum(distances)
        lower = math.fsum(wrong_min)
        upper = math.fsum(wrong_max)

        need(legs > 0, "No audited legs")

        if mode == "directed":
            need(lower == upper == 0.0,
                 "Directed wrong-way exposure")

        return {
            "routing": mode,
            "route_rows": row_count,
            "legs": legs,
            "distance_m": total,
            "wrong_way_min_m": lower,
            "wrong_way_max_m": upper,
            "wrong_way_min_percent": (
                100 * lower / total if total else None
            ),
            "wrong_way_max_percent": (
                100 * upper / total if total else None
            ),
            "affected_every_shortest_path": affected_every,
            "affected_any_shortest_path": affected_any,
            "ambiguous_exposure_legs": ambiguous,
            "maximum_distance_error_m": max_error
        }

    def audit_leg_csv(self, raw, expected_job_id, mode):
        reader = csv.DictReader(
            io.StringIO(raw.decode("utf-8-sig"))
        )

        required = {
            "run_id", "vehicle_id", "start_node",
            "end_node", "distance_m"
        }

        need(
            required <= set(reader.fieldnames or []),
            "Missing completed-leg export columns"
        )

        grouped = defaultdict(list)

        for row in reader:
            need(
                row["run_id"] == expected_job_id,
                "Leg export job identity mismatch"
            )

            need(
                1 <= int(row["vehicle_id"]) <= 12,
                "Invalid leg vehicle identity"
            )

            u = int(row["start_node"])
            v = int(row["end_node"])
            length = float(row["distance_m"])

            need(math.isfinite(length) and length >= 0,
                 "Invalid leg distance")

            reconstructed, _, _ = self.route(u, v, mode)

            need(
                abs(length - reconstructed) <= DISTANCE_TOL_M,
                "Individual completed-leg distance mismatch"
            )

            grouped[(u, v)].append(length)

        frequencies = [
            {
                "start_node": u,
                "end_node": v,
                "count": len(values),
                "distance_m": math.fsum(values)
            }
            for (u, v), values in sorted(grouped.items())
        ]

        return self.audit_rows(frequencies, mode), frequencies
