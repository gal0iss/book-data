import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from itertools import combinations
from statistics import mean

import networkx as nx
from graphs import graph


# None = conectar todos los libros de la biblioteca.
SOURCE_BOOKS = ["book:2", "book:5", "book:10"]
TOP_K = 3


def rank_books_for_group(G, weighted, sources):
    if not sources:
        raise ValueError("Selecciona al menos un libro de origen")

    distances = {
        source: nx.single_source_dijkstra_path_length(
            weighted, source, weight="weight"
        )
        for source in sources
    }

    ranking = []
    for node, data in G.nodes(data=True):
        if data["node_type"] != "book" or node in sources:
            continue

        # Solo candidatos alcanzables desde todos los libros de origen.
        if any(node not in distances[source] for source in sources):
            continue

        costs = [distances[source][node] for source in sources]
        ranking.append({
            "book_id": node,
            "name": data["name"],
            "distance": mean(costs),
            "max_distance": max(costs),
            "individual_distances": costs,
        })

    # Menor promedio primero; en empate, menor distancia al origen más lejano.
    return sorted(ranking, key=lambda b: (
        b["distance"], b["max_distance"], b["book_id"]
    ))


def connect_books(G, weighted, books):
    # Unir los mejores caminos ponderados entre cada par de libros.
    books = list(dict.fromkeys(books))
    selected_edges = set()

    for source, target in combinations(books, 2):
        path = nx.dijkstra_path(weighted, source, target, weight="weight")

        for a, b in zip(path, path[1:]):
            # Recuperar las relaciones originales, en ambos sentidos.
            for u, v in ((a, b), (b, a)):
                for key in (G.get_edge_data(u, v) or {}):
                    selected_edges.add((u, v, key))

    # No incluir aristas ajenas a los caminos seleccionados.
    result = G.edge_subgraph(selected_edges).copy()
    result.add_nodes_from((book, G.nodes[book]) for book in books)
    return result


def show_group(G, weighted, sources, recommendations=(), filename=None):
    selected = list(sources) + list(recommendations)
    subgraph = connect_books(G, weighted, selected)

    # Etiquetas solo en la copia de visualización.
    for book in sources:
        subgraph.nodes[book]["name"] += " [Origen]"
    for book in recommendations:
        subgraph.nodes[book]["name"] += " [Recomendado]"

    return graph.visualize_graph(subgraph, filename=filename)


if __name__ == "__main__":
    graph.DATA = graph.ROOT / "data" / "semantic_normalization" / "codex_test_20"
    G = graph.build_graph()
    weighted = graph.build_weighted_graph(G)

    sources = (
        [node for node, data in G.nodes(data=True)
        if data["node_type"] == "book"]
        if SOURCE_BOOKS is None else list(dict.fromkeys(SOURCE_BOOKS))
    )
    if not sources:
        raise ValueError("Selecciona al menos un libro de origen")
    for source in sources:
        if source not in G or G.nodes[source]["node_type"] != "book":
            raise ValueError(f"Libro de origen inexistente: {source}")

    print("\nLibros de origen:")
    for source in sources:
        print(f"- {G.nodes[source]['name']}")

    ranking = rank_books_for_group(G, weighted, sources)
    recommendations = ranking[:TOP_K]

    print("\nRecomendaciones para el grupo:")
    for i, book in enumerate(recommendations, start=1):
        print(f"{i}. {book['name']} | Distancia media: {book['distance']:.2f}")
        for source, distance in zip(sources, book["individual_distances"]):
            print(f"   {G.nodes[source]['name']}: {distance:.2f}")
    if not recommendations:
        print("No hay otros libros alcanzables desde todos los orígenes.")

    # Grafo de los libros de origen.
    show_group(G, weighted, sources, filename="graph_group_sources.html")

    # Grafo del grupo original más los libros recomendados.
    if recommendations:
        show_group(G, weighted, sources,
                    [book["book_id"] for book in recommendations],
                    filename="graph_group_recommendations.html")

