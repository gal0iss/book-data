import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from html import escape
from itertools import count

import webbrowser
from pyvis.network import Network

_views = count(1)
HTML_DIR = Path(__file__).resolve().parent / "html"


def visualize_graph(G, filename=None, open_browser=True):
    """Render shared PyVis styling without changing graph data."""
    path = Path(filename or f"graph_view_{next(_views)}.html")
    if not path.is_absolute():
        path = HTML_DIR / path
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    net = Network(height="850px", width="100%", bgcolor="#111827",
                  font_color="white", directed=G.is_directed(),
                  cdn_resources="in_line")
    for node, data in G.nodes(data=True):
        net.add_node(node, label=data["name"],
                     title=escape(data.get("definition", data["name"])),
                     color=("#3B82F6" if data["node_type"] == "book"
                            else "#F59E0B" if data.get("is_general")
                            else "#10B981"))
    for i, (a, b, data) in enumerate(G.edges(data=True)):
        details = [data.get("relation_type", ""),
                   data.get("strength", data.get("relevance", "")),
                   data.get("explanation", "")]
        net.add_edge(a, b, id=f"edge:{i}",
                     title="<br>".join(escape(x) for x in details if x))
    net.show_buttons(filter_=["physics"])
    path.write_text(net.generate_html(notebook=False), encoding="utf-8")
    if open_browser:
        webbrowser.open(path.as_uri())
    print(f"Visualizacion: {path}")
    return path


if __name__ == "__main__":
    from graphs.graph import build_graph
    visualize_graph(build_graph(), "graph.html")
