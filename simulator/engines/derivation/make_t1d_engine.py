#!/usr/bin/env python3
"""Build the guarded W8-T1D routing engine from the frozen W5 engine.

Usage: python3 -I make_t1d_engine.py <frozen backend_source.py> <out patched.py>

Every replacement must match exactly once in the frozen source, whose SHA-256 must be
86b01604...; otherwise nothing is written. Behaviour in V2_ROUTING_MODE=undirected
(the default) is unchanged: the routing graph is the same object as the frozen
undirected graph, cache contents are the same, and no new output file, log line or
run-setting field is written. In V2_ROUTING_MODE=directed only routing changes:

  * the module graph G stays the frozen undirected graph and is still used for
    validation, the depot catalogue, nearest-node snapping, demand generation and
    node coordinates, so depot catalogue and canonical workloads are identical;
  * ROUTING_G, the MultiDiGraph read from the same graphml bytes without
    to_undirected, is used by shortest_path (all plan, direct-trip, ride-limit,
    terminal-return and charging legs go through it via SharedRideEngine._leg),
    by safe_edge_data (leg lengths, executed-leg progress, edge geometry) and by
    summarize_direct_depot_accessibility;
  * the path cache key carries the routing mode and the cache is tied to ROUTING_G;
    the routing mode is read once per process and cannot change;
  * a missing directed path is recorded in NO_DIRECTED_PATH_EVENTS; a missing path
    between two nodes of the main strongly connected component is an integrity
    failure and raises.
"""
import hashlib
import sys

FROZEN = "86b01604443978687e8b4f01c4643f8239635cd529b3dd98d0c4ede051711f62"

R = []


def rep(old, new, tag):
    R.append((old, new, tag))


rep('''# ── Graph helpers ─────────────────────────────────────────────────
def safe_edge_data(u, v):
    data_all = G.get_edge_data(u, v)
''', '''# W8-T1D: routing condition, read once for the life of the process.
ROUTING_MODE = os.environ.get("V2_ROUTING_MODE", "undirected")
if ROUTING_MODE not in ("undirected", "directed"):
    raise ValueError("V2_ROUTING_MODE must be 'undirected' or 'directed'.")
ROUTING_G = None
ROUTING_FINGERPRINT = {}
NO_DIRECTED_PATH_EVENTS = []
_ROUTING_MAIN_COMPONENT = frozenset()


def _configure_routing_graph(graph_bytes):
    """Set the routing graph once, after G has been validated and published."""
    global ROUTING_G, ROUTING_FINGERPRINT, _ROUTING_MAIN_COMPONENT

    if ROUTING_G is not None:
        raise RuntimeError("The routing graph is already configured for this process.")

    if ROUTING_MODE == "undirected":
        ROUTING_G = G
        _ROUTING_MAIN_COMPONENT = frozenset(G.nodes)
        ROUTING_FINGERPRINT = {
            "routing_mode": "undirected",
            "graph_sha256": hashlib.sha256(graph_bytes).hexdigest(),
            "routing_graph_is_module_graph": True,
        }
        return ROUTING_G

    directed = ox.load_graphml(graphml_str=graph_bytes.decode("utf-8-sig"))
    if not directed.is_directed():
        raise ValueError("Directed routing requires a directed source graph.")
    if set(directed.nodes) != set(G.nodes):
        raise ValueError("Directed routing graph and module graph differ in nodes.")
    for n, data in directed.nodes(data=True):
        if (float(data["x"]), float(data["y"])) != (float(G.nodes[n]["x"]), float(G.nodes[n]["y"])):
            raise ValueError(f"Node {n} coordinates differ between routing and module graph.")
    for u, v, key, data in directed.edges(keys=True, data=True):
        length = float(data.get("length", math.nan))
        if not math.isfinite(length) or length <= 0.0:
            raise ValueError(f"Arc {u} -> {v} (key {key}) has invalid length {length!r}.")
        data["length"] = length

    components = sorted(nx.strongly_connected_components(directed), key=len, reverse=True)
    pairs = {(u, v) for u, v in directed.edges() if u != v}
    ROUTING_FINGERPRINT = {
        "routing_mode": "directed",
        "graph_sha256": hashlib.sha256(graph_bytes).hexdigest(),
        "routing_graph_is_module_graph": False,
        "nodes": directed.number_of_nodes(),
        "arcs": directed.number_of_edges(),
        "ordered_pairs_without_reverse": sum((v, u) not in pairs for u, v in pairs),
        "strongly_connected_component_sizes": [len(c) for c in components],
    }
    _ROUTING_MAIN_COMPONENT = frozenset(components[0])
    ROUTING_G = directed
    logger.info("[Graph] W8-T1D directed routing graph configured: %s", ROUTING_FINGERPRINT)
    return ROUTING_G


def _record_no_directed_path(src, dst):
    try:
        now = float(simulation_time_s())
    except Exception:
        now = None
    event = {"source": int(src), "target": int(dst), "simulation_time_s": now}
    NO_DIRECTED_PATH_EVENTS.append(event)
    if src in _ROUTING_MAIN_COMPONENT and dst in _ROUTING_MAIN_COMPONENT:
        raise RuntimeError(
            f"W8-T1D integrity failure: no directed path between {src} and {dst} "
            "inside the main strongly connected component."
        )


def routing_record():
    """Routing fingerprint and missing-path events for the execution receipt."""
    return {
        **ROUTING_FINGERPRINT,
        "no_directed_path_events": list(NO_DIRECTED_PATH_EVENTS),
    }


# ── Graph helpers ─────────────────────────────────────────────────
def safe_edge_data(u, v):
    graph = G if ROUTING_G is None else ROUTING_G
    data_all = graph.get_edge_data(u, v)
''', "routing configuration and safe_edge_data")

rep('''    G = loaded_graph
    INPUT_FINGERPRINTS["road_graph"] = graph_fingerprint
    logger.info("[Graph] Loaded fixed local road graph from %s", GRAPH_PATH)
    return G
''', '''    G = loaded_graph
    INPUT_FINGERPRINTS["road_graph"] = graph_fingerprint
    logger.info("[Graph] Loaded fixed local road graph from %s", GRAPH_PATH)
    _configure_routing_graph(graph_bytes)
    return G
''', "load_graph configures routing graph")

rep('''    candidate_paths = [
        nx.single_source_dijkstra(
            G, node, weight="length"
        )[1]
        for node in active_nodes
''', '''    candidate_paths = [
        nx.single_source_dijkstra(
            ROUTING_G, node, weight="length"
        )[1]
        for node in active_nodes
''', "direct depot accessibility on routing graph")

rep('''    _PATH_CACHE.clear()
    _ROUTE_TIME_ENERGY_CACHE.clear()
    _PATH_CACHE_GRAPH = G


def shortest_path(src, dst):
    # A replacement graph must not reuse paths from the previous graph.
    if G is not _PATH_CACHE_GRAPH:
        clear_path_cache()

    key = (src, dst)

    if key not in _PATH_CACHE:
        try:
            path = nx.shortest_path(G, src, dst, weight="length")
        except nx.NetworkXNoPath:
            logger.warning(
                "[Graph] No path between %s and %s", src, dst
            )
            path = []
''', '''    _PATH_CACHE.clear()
    _ROUTE_TIME_ENERGY_CACHE.clear()
    _PATH_CACHE_GRAPH = ROUTING_G


def shortest_path(src, dst):
    # A replacement graph must not reuse paths from the previous graph.
    if ROUTING_G is not _PATH_CACHE_GRAPH:
        clear_path_cache()

    key = (ROUTING_MODE, src, dst)

    if key not in _PATH_CACHE:
        try:
            path = nx.shortest_path(ROUTING_G, src, dst, weight="length")
        except nx.NetworkXNoPath:
            logger.warning(
                "[Graph] No path between %s and %s", src, dst
            )
            path = []
            if ROUTING_MODE == "directed":
                _record_no_directed_path(src, dst)
''', "shortest_path on routing graph, mode-keyed cache, guarded missing path")


def main(src, dst):
    raw = open(src, "rb").read()
    if hashlib.sha256(raw).hexdigest() != FROZEN:
        sys.exit("STOP: input is not the frozen W5 engine")
    s = raw.decode("utf-8")
    for old, new, tag in R:
        n = s.count(old)
        if n != 1:
            sys.exit(f"STOP: '{tag}' matched {n} times; nothing written")
        s = s.replace(old, new)
    open(dst, "w", encoding="utf-8", newline="").write(s)
    print(f"{len(R)} replacements applied; output sha256 {hashlib.sha256(s.encode()).hexdigest()}")


if __name__ == "__main__":
    main(*sys.argv[1:])
