"""Build a domain graph from normalized data and data/taxonomy.json."""
import json
from pathlib import Path
import networkx as nx

ROOT = Path(__file__).resolve().parents[1]

def build_graph(data_dir: Path, taxonomy_path: Path = ROOT / "data" / "taxonomy.json") -> nx.Graph:
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    normalized = json.loads((data_dir / "normalized.json").read_text(encoding="utf-8"))
    graph = nx.Graph()
    for parent, children in taxonomy.items():
        graph.add_node(parent, node_type="domain")
        for child in children:
            graph.add_node(child, node_type="domain")
            graph.add_edge(parent, child, relation_type="taxonomy")
    for concept in normalized["normalized_concepts"]:
        domains = concept["domains"]
        for domain in domains:
            graph.add_node(domain, node_type="domain")
            graph.add_edge(concept["id"], domain, relation_type="has_domain", name=concept["name"])
    return graph


def export_gexf(graph: nx.Graph, filename: Path | str = ROOT / "graphs" / "graph_domains.gexf") -> Path:
    """Export the domain graph for Gephi, without modifying the original graph."""
    path = Path(filename)
    exported = graph.copy()
    for node, data in exported.nodes(data=True):
        data["label"] = data.get("name", str(node))
    nx.write_gexf(exported, path, encoding="utf-8")
    return path


if __name__ == "__main__":
    graph = build_graph(ROOT / "data" / "semantic_normalization" / "codex_test_20")
    print(f"Nodos: {graph.number_of_nodes()}")
    print(f"Aristas: {graph.number_of_edges()}")
    path = export_gexf(graph)
    print(f"Grafo exportado: {path}")
