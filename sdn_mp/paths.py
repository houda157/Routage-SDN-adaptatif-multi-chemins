"""Candidate paths (owner: M1). Pure Python on a NetworkX graph."""
import itertools
import zlib

import networkx as nx


def shortest_by_delay(g, s, d):
    """B0: nominal shortest path, weight = configured link delay."""
    return nx.shortest_path(g, s, d, weight="delay_ms")


def ecmp_choice(g, s, d, key):
    """ECMP: hash the flow key over all equal-hop shortest paths (like an OSPF-ECMP router)."""
    paths = sorted(nx.all_shortest_paths(g, s, d))
    return paths[zlib.crc32(key.encode()) % len(paths)]


def k_paths(g, s, d, k, forbidden_links=()):
    """K loop-free candidate paths, shortest delay first, avoiding forbidden links."""
    if forbidden_links:
        g = g.copy()
        g.remove_edges_from([e for e in g.edges if f"{e[0]}-{e[1]}" in forbidden_links])
    try:
        return list(itertools.islice(nx.shortest_simple_paths(g, s, d, weight="delay_ms"), k))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []
