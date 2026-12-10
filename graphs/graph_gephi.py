import networkx as nx
from graph import build_graph

G = build_graph()

for node, data in G.nodes(data=True):
    data["label"] = data["name"]

nx.write_gexf(G, "book_data.gexf")

print("Grafo exportado correctamente")