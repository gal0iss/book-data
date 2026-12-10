import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from itertools import combinations
from statistics import mean

from graphs import graph
from graphs.graph_group import rank_books_for_group, show_group

# Configuración del experimento
SOURCE_BOOKS = ["book:2", "book:5", "book:10"]
TOP_K = 3
TOP_SETS = 5


def score_set(books, sources):
    """Evalúa la cobertura del grupo por el conjunto de recomendaciones."""
    nearest = {}
    for i, source in enumerate(sources):
        best = min(books, key=lambda b: (
            b["individual_distances"][i], b["book_id"]
        ))
        nearest[source] = {
            "book_id": best["book_id"],
            "distance": best["individual_distances"][i],
        }

    costs = [item["distance"] for item in nearest.values()]
    return {
        "books": tuple(books),
        "coverage": mean(costs),
        "worst_coverage": max(costs),
        "mean_distance": mean(b["distance"] for b in books),
        "nearest": nearest,
    }


def rank_sets(ranking, sources, k=3):
    if not sources or k < 1:
        raise ValueError("Se requieren orígenes y k >= 1")
    if len(ranking) < k:
        raise ValueError(f"Solo hay {len(ranking)} candidatos alcanzables; se necesitan {k}")
    results = [score_set(books, sources) for books in combinations(ranking, k)]
    # Primero cobertura media; luego peor caso y cercanía global.
    return sorted(results, key=lambda s: (
        s["coverage"], s["worst_coverage"], s["mean_distance"],
        tuple(sorted(b["book_id"] for b in s["books"]))
    ))


def print_set(G, result, sources):
    print("Libros: " + " | ".join(b["name"] for b in result["books"]))
    print(f"  Cobertura media: {result['coverage']:.2f}")
    print(f"  Peor cobertura: {result['worst_coverage']:.2f}")
    print(f"  Distancia media de todos los pares: {result['mean_distance']:.2f}")
    for source in sources:
        match = result["nearest"][source]
        name = G.nodes[match["book_id"]]["name"]
        print(f"  {G.nodes[source]['name']} -> {name}: {match['distance']:.2f}")


def main():
    graph.DATA = graph.ROOT / "data" / "semantic_normalization" / "codex_test_20"
    G = graph.build_graph()
    weighted = graph.build_weighted_graph(G)
    sources = list(dict.fromkeys(SOURCE_BOOKS))
    if not sources:
        raise ValueError("Selecciona al menos un libro de origen")
    for source in sources:
        if source not in G or G.nodes[source]["node_type"] != "book":
            raise ValueError(f"Libro de origen inexistente: {source}")

    print("\nLibros de origen:")
    for source in sources:
        print(f"- {G.nodes[source]['name']}")

    ranking = rank_books_for_group(G, weighted, sources)
    results = rank_sets(ranking, sources, TOP_K)
    baseline = score_set(ranking[:TOP_K], sources)
    best = results[0]

    print(f"\nCombinaciones evaluadas: {len(results)}")
    print("\nMÉTODO ANTERIOR: mejores libros individualmente")
    print_set(G, baseline, sources)
    print("\nMÉTODO NUEVO: mejor conjunto de libros")
    print_set(G, best, sources)

    print("\nMejores combinaciones:")
    for i, result in enumerate(results[:TOP_SETS], start=1):
        names = " | ".join(b["name"] for b in result["books"])
        print(f"{i}. {names} | Cobertura: {result['coverage']:.2f}")

    # Comparación visual con la misma función del experimento anterior.
    print("\nVisualización: método anterior")
    show_group(G, weighted, sources, [b["book_id"] for b in baseline["books"]],
               filename="graph_collective_baseline.html")
    print("\nVisualización: método colectivo")
    show_group(G, weighted, sources, [b["book_id"] for b in best["books"]],
               filename="graph_collective_best.html")


if __name__ == "__main__":
    main()
