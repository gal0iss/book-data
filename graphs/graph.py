import sys
from pathlib import Path
import json
import networkx as nx
from itertools import islice

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))



ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "semantic_normalization" / "codex_test_20"
DATA_DIRS = (DATA.parent / "codex_test", DATA)  # Lowest to highest priority.




def find_best_paths(G, source, target, k=5):
    weighted = build_weighted_graph(G)

    paths = list(islice(
        nx.shortest_simple_paths(
            weighted,
            source,
            target,
            weight="weight"
        ),
        k
    ))

    for i, path in enumerate(paths, start=1):
        cost = nx.path_weight(weighted, path, weight="weight")

        names = [G.nodes[node]["name"] for node in path]

        print(f"\nCamino {i}")
        print(f"Coste: {cost}")
        print(f"Saltos: {len(path) - 1}")
        print(" → ".join(names))

    return paths
def get_subgraph(G, node_id, depth=2):
    undirected = G.to_undirected()

    nodes = nx.single_source_shortest_path_length(
        undirected,
        node_id,
        cutoff=depth
    )

    return G.subgraph(nodes.keys()).copy()
    
def build_graph(data_dirs=None):
    normalized = {"normalized_concepts": [], "concept_relations": []}
    sources = {}
    claimed_books = set()
    directories = DATA_DIRS if data_dirs is None else tuple(data_dirs)
    for index in reversed(range(len(directories))):
        directory = directories[index]
        batch = json.loads((directory / "normalized.json").read_text(encoding="utf-8"))
        batch_sources = json.loads((directory / "sources.json").read_text(encoding="utf-8"))
        selected = {key: value for key, value in batch_sources.items()
                    if value["book_id"] not in claimed_books}
        claimed_books.update(value["book_id"] for value in batch_sources.values())
        retained = []
        for concept in batch["normalized_concepts"]:
            refs = [key for key in concept["source_ids"] if key in selected]
            if refs:
                retained.append({**concept, "source_ids": refs})
        kept_ids = {concept["id"] for concept in retained}
        # Keep source-free parents only when two retained children justify them.
        for concept in batch["normalized_concepts"]:
            if not concept["source_ids"]:
                children = {r["source_id"] for r in batch["concept_relations"]
                            if r["relation_type"] == "specialization_of"
                            and r["target_id"] == concept["id"]
                            and r["source_id"] in kept_ids}
                if len(children) >= 2:
                    retained.append(concept)
                    kept_ids.add(concept["id"])
        # Separate experiment-local identifiers; preserve IDs of the newest run.
        prefix = "" if index == len(directories) - 1 else f"experiment:{index}:"
        sources.update({prefix + key: value for key, value in selected.items()})
        normalized["normalized_concepts"].extend(
            {**c, "id": prefix + c["id"],
             "source_ids": [prefix + key for key in c["source_ids"]]}
            for c in retained)
        normalized["concept_relations"].extend(
            {**r, "source_id": prefix + r["source_id"],
             "target_id": prefix + r["target_id"]}
            for r in batch["concept_relations"]
            if r["source_id"] in kept_ids and r["target_id"] in kept_ids)

    G = nx.MultiDiGraph()

    for concept in normalized["normalized_concepts"]:
        concept_id = concept["id"]

        # Crear nodo conceptual
        G.add_node(
            concept_id,
            node_type="concept",
            name=concept["name"],
            definition=concept["definition"],
            domains=concept["domains"],
            is_general=not concept["source_ids"]
        )

        for source_id in concept["source_ids"]:
            source = sources[source_id]
            book_id = f"book:{source['book_id']}"

            # Crear nodo bibliográfico
            G.add_node(
                book_id,
                node_type="book",
                name=Path(source["file"]).stem.replace("_", " ")
            )

            # Relacionar libro con concepto
            G.add_edge(
                book_id,
                concept_id,
                relation_type="has_concept",
                relevance=source["relevance"],
                explanation=source["explanation"]
            )

    # Relaciones entre conceptos
    for relation in normalized["concept_relations"]:
        G.add_edge(
            relation["source_id"],
            relation["target_id"],
            relation_type=relation["relation_type"],
            strength=relation["strength"],
            explanation=relation["explanation"]
        )

    return G

def find_path(G, source, target):
    weighted = build_weighted_graph(G)

    path = nx.dijkstra_path(
        weighted,
        source,
        target,
        weight="weight"
    )

    cost = nx.path_weight(weighted, path, weight="weight")

    print(f"Coste total: {cost}")

    for a, b in zip(path, path[1:]):
        print(f"\n{G.nodes[a]['name']}")
        print(f"  ↓")

        edges = G.get_edge_data(a, b) or G.get_edge_data(b, a)

        for edge in edges.values():
            print(f"  Relación: {edge['relation_type']}")
            print(f"  Explicación: {edge['explanation']}")

    print(f"\n{G.nodes[path[-1]]['name']}")

    return G.subgraph(path).copy()

def visualize_graph(G, filename=None, open_browser=True):
    from graphs.graph_visual import visualize_graph as render_graph

    return render_graph(G, filename, open_browser)

def rank_books(G, source):
    weighted = build_weighted_graph(G)

    distances = nx.single_source_dijkstra_path_length(
        weighted,
        source,
        weight="weight"
    )

    ranking = []

    for node, distance in distances.items():
        if node != source and G.nodes[node]["node_type"] == "book":
            ranking.append({
                "book_id": node,
                "name": G.nodes[node]["name"],
                "distance": distance
            })

    return sorted(ranking, key=lambda x: x["distance"])

def build_weighted_graph(G):
    weighted = nx.Graph()

    weighted.add_nodes_from(G.nodes(data=True))

    relevance_cost = {
        "central": 0.5,
        "secondary": 1.0,
        "peripheral": 1.5
    }

    strength_cost = {
        "strong": 1.0,
        "moderate": 1.5,
        "weak": 2.5
    }

    for a, b, data in G.edges(data=True):

        if data["relation_type"] == "has_concept":
            cost = relevance_cost[data["relevance"]]

        elif data["relation_type"] == "specialization_of":
            cost = 0.5

        else:
            cost = strength_cost[data["strength"]]

        if weighted.has_edge(a, b):
            cost = min(cost, weighted[a][b]["weight"])

        weighted.add_edge(a, b, weight=cost)

    return weighted


if __name__ == "__main__":
    G = build_graph()

    SOURCE = "book:11"
    TARGET = "book:15"
    DEPTH = 2

    subgraph = get_subgraph(G, SOURCE, depth=DEPTH)

    print("Nodos:", subgraph.number_of_nodes())
    print("Aristas:", subgraph.number_of_edges())


    ranking = rank_books(G, SOURCE)

    for i, book in enumerate(ranking, start=1):
        print(f"{i}. {book['name']} | Distancia: {book['distance']}")

    paths = find_best_paths(G, SOURCE, TARGET, k=5)

    for i, path in enumerate(paths, start=1):
        print(f"Visualizando camino {i}")
        visualize_graph(G.subgraph(path).copy(), f"graph_path_{i}.html")
