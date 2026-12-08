"""Evidence and decision graph utilities.

This module builds a directed graph (NetworkX ``DiGraph``) that connects the
individual pieces of evidence with policy rule nodes and the final decision
node. The graph is useful for visualising how each evidence item *supports*
or *contradicts* a rule, which rules *require* which evidence, and which pieces
of information are *missing*.

The primary public helpers are:

* ``build_evidence_graph`` – constructs the ``DiGraph`` for a given case.
* ``draw_graph_matplotlib`` – renders the graph using Matplotlib (compatible
  with Streamlit via ``st.pyplot``).
* ``render_graph_pyvis`` – optional renderer that produces an interactive HTML
  visualization using PyVis. If PyVis is not installed the function falls back
  to the Matplotlib renderer.

Node colour coding:
* ``verified``      → green
* ``unverified``    → orange
* ``conflicting``   → red
* ``missing``       → gray (used for missing‑information placeholder nodes)
* ``policy``        → teal
* ``decision``      → purple
"""

from __future__ import annotations

from typing import List, Dict, Any

import networkx as nx
import matplotlib.pyplot as plt

# Optional PyVis import – wrapped in a try/except so the package is not a hard
# requirement.
try:
    from pyvis.network import Network  # type: ignore
except Exception:  # pragma: no cover
    Network = None  # type: ignore

# ---------------------------------------------------------------------------
# Colour maps for node status
# ---------------------------------------------------------------------------
NODE_COLOR_MAP = {
    "verified": "#4caf50",      # green
    "unverified": "#ff9800",    # orange
    "conflicting": "#f44336",   # red
    "missing": "#9e9e9e",       # gray
    "policy": "#009688",        # teal
    "decision": "#9c27b0",      # purple
}

EDGE_LABEL_MAP = {
    "supports": "supports",
    "contradicts": "contradicts",
    "requires": "requires",
    "missing": "missing",
}

# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_evidence_graph(
    case_id: str,
    evidence: List[Any],
    policy_checks: List[Any],
    decision: Dict[str, Any],
    missing_fields: List[str] | None = None,
) -> nx.DiGraph:
    """Create a NetworkX ``DiGraph`` linking evidence → policy → decision.

    Parameters
    ----------
    case_id: str
        Identifier for the case – stored as a graph attribute.
    evidence: List[Evidence]
        List of :class:`trustchain.core.models.Evidence` objects.
    policy_checks: List[PolicyCheck]
        List of policy check objects.
    decision: dict
        Decision dict returned by ``make_decision``.
    missing_fields: optional list of field names absent from the case.
    """
    G = nx.DiGraph(case_id=case_id)

    # Add evidence nodes with colour based on status
    for ev in evidence:
        node_id = f"evidence:{ev.field}:{ev.source}"
        G.add_node(
            node_id,
            label=f"{ev.field}\n({ev.source})",
            status=ev.status,
            color=NODE_COLOR_MAP.get(ev.status, "#000000"),
        )

    # Add placeholders for missing fields
    if missing_fields:
        for mf in missing_fields:
            node_id = f"missing:{mf}"
            G.add_node(
                node_id,
                label=f"{mf}\n(missing)",
                status="missing",
                color=NODE_COLOR_MAP["missing"],
            )

    # Policy rule nodes
    for pc in policy_checks:
        node_id = f"policy:{pc.rule_name}"
        G.add_node(
            node_id,
            label=pc.rule_name.replace("_", " ").title(),
            status="policy",
            color=NODE_COLOR_MAP["policy"],
        )

    # Decision node
    decision_node = "decision"
    G.add_node(
        decision_node,
        label=decision["decision"],
        status="decision",
        color=NODE_COLOR_MAP["decision"],
    )

    # Connect evidence to policies
    for pc in policy_checks:
        policy_node = f"policy:{pc.rule_name}"
        related_fields: List[str] = []
        if "credit_score" in pc.rule_name:
            related_fields.append("credit_score")
        if "emi_ratio" in pc.rule_name:
            related_fields.extend(["monthly_income", "existing_emi"])
        if "income_document" in pc.rule_name:
            related_fields.append("income_document_uploaded")

        for ev in evidence:
            if ev.field in related_fields:
                edge_type = "supports" if pc.passed else "contradicts"
                G.add_edge(
                    f"evidence:{ev.field}:{ev.source}",
                    policy_node,
                    label=EDGE_LABEL_MAP[edge_type],
                )
        # Missing fields connections
        if missing_fields:
            for mf in set(related_fields) - {e.field for e in evidence}:
                missing_node = f"missing:{mf}"
                if G.has_node(missing_node):
                    G.add_edge(missing_node, policy_node, label=EDGE_LABEL_MAP["missing"])
        # Policy requires decision
        G.add_edge(policy_node, decision_node, label=EDGE_LABEL_MAP["requires"])

    return G

# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def draw_graph_matplotlib(G: nx.DiGraph, figsize: tuple[int, int] = (12, 8)):
    """Render a NetworkX graph with Matplotlib and return the ``Figure``.
    Node colours are taken from the ``color`` attribute; edge labels from the
    ``label`` attribute.
    """
    pos = nx.spring_layout(G, seed=42)
    node_colors = [G.nodes[n].get("color", "#000000") for n in G.nodes]
    labels = {n: G.nodes[n].get("label", n) for n in G.nodes}
    edge_labels = nx.get_edge_attributes(G, "label")

    fig, ax = plt.subplots(figsize=figsize)
    nx.draw_networkx_nodes(G, pos, node_color=node_colors, ax=ax, node_size=1500)
    nx.draw_networkx_labels(G, pos, labels=labels, font_size=9, ax=ax)
    nx.draw_networkx_edges(G, pos, arrowstyle="->", arrowsize=15, ax=ax)
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_color="gray", ax=ax)
    ax.set_axis_off()
    plt.tight_layout()
    return fig


def render_graph_pyvis(G: nx.DiGraph, height: str = "600px", width: str = "100%") -> str:
    """Render an interactive PyVis network and return the HTML string.

    If PyVis is not installed, falls back to a static Matplotlib image encoded
    as a base64 data URI.
    """
    if Network is None:  # pragma: no cover
        # Fallback to Matplotlib PNG data URI
        import base64
        from io import BytesIO
        fig = draw_graph_matplotlib(G)
        buf = BytesIO()
        fig.savefig(buf, format="png")
        buf.seek(0)
        img_b64 = base64.b64encode(buf.read()).decode()
        return f"<img src='data:image/png;base64,{img_b64}' width='100%'>"

    net = Network(height=height, width=width, directed=True)
    for n, attrs in G.nodes(data=True):
        net.add_node(
            n,
            label=attrs.get("label", n),
            color=attrs.get("color", "#cccccc"),
            title=str(attrs),
        )
    for src, dst, attrs in G.edges(data=True):
        net.add_edge(src, dst, label=attrs.get("label", ""))
    net.toggle_physics(True)
    return net.generate_html()
