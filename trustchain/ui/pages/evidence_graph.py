"""Evidence Graph page — layered readable DAG with legend and clear edge labels."""

from __future__ import annotations

from typing import Dict, List, Tuple

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from trustchain.core.audit import check_missing_information
from trustchain.core.graph import (
    build_evidence_graph,
    draw_graph_matplotlib,
    render_graph_pyvis,
)
from trustchain.ui.components import empty_state, page_header
from trustchain.ui.theme import get_palette

REQUIRED_FIELDS: List[str] = [
    "monthly_income",
    "existing_emi",
    "credit_score",
    "employment_years",
    "income_document_uploaded",
]


def _layered_positions(graph) -> Dict[str, Tuple[float, float]]:
    """Assign clean 3-column DAG coordinates: Evidence/Missing -> Policy -> Decision."""
    left_nodes = sorted([n for n in graph.nodes if n.startswith("evidence:") or n.startswith("missing:")])
    mid_nodes = sorted([n for n in graph.nodes if n.startswith("policy:")])
    right_nodes = [n for n in graph.nodes if n == "decision"]

    pos: Dict[str, Tuple[float, float]] = {}

    def _place_column(nodes: List[str], x_coord: float) -> None:
        count = len(nodes)
        if count == 0:
            return
        if count == 1:
            pos[nodes[0]] = (x_coord, 0.5)
            return
        for idx, node in enumerate(nodes):
            y_coord = 1.0 - (idx / (count - 1))
            pos[node] = (x_coord, y_coord)

    _place_column(left_nodes, 0.0)
    _place_column(mid_nodes, 1.0)
    _place_column(right_nodes, 2.0)
    return pos


def _render_plotly_dag(graph, final_status: str, policy_map: Dict[str, bool], theme_mode: str) -> None:
    palette = get_palette(theme_mode)
    pos = _layered_positions(graph)
    fig = go.Figure()

    edge_colors = {
        "supports": palette["green"],
        "contradicts": palette["red"],
        "requires": palette["accent"],
        "missing": palette["grey"],
    }

    # Draw edges and midpoint labels
    edge_label_x: List[float] = []
    edge_label_y: List[float] = []
    edge_label_text: List[str] = []
    edge_label_colors: List[str] = []

    edges = list(graph.edges(data=True))
    for idx, (src, dst, attrs) in enumerate(edges):
        if src not in pos or dst not in pos:
            continue
        x0, y0 = pos[src]
        x1, y1 = pos[dst]
        rel = attrs.get("label", "")
        color = edge_colors.get(rel, palette["grey"])
        dash = "dot" if rel == "missing" else "solid"

        fig.add_trace(
            go.Scatter(
                x=[x0, x1],
                y=[y0, y1],
                mode="lines",
                line=dict(color=color, width=2.4, dash=dash),
                hoverinfo="text",
                hovertext=f"{src} —[{rel}]→ {dst}",
                showlegend=False,
            )
        )

        # Slight vertical jitter on midpoint labels so parallel labels stay readable
        t = 0.46 if idx % 2 == 0 else 0.54
        mx = x0 + (x1 - x0) * t
        my = y0 + (y1 - y0) * t + (0.025 if idx % 2 == 0 else -0.025)
        edge_label_x.append(mx)
        edge_label_y.append(my)
        edge_label_text.append(rel)
        edge_label_colors.append(color)

    if edge_label_x:
        fig.add_trace(
            go.Scatter(
                x=edge_label_x,
                y=edge_label_y,
                mode="text",
                text=edge_label_text,
                textfont=dict(size=11, color=edge_label_colors),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    # Draw nodes
    node_x: List[float] = []
    node_y: List[float] = []
    node_colors: List[str] = []
    node_borders: List[str] = []
    node_labels: List[str] = []
    node_hover: List[str] = []

    for node_id, attrs in graph.nodes(data=True):
        if node_id not in pos:
            continue
        x, y = pos[node_id]
        status = attrs.get("status", "unknown")
        raw_label = attrs.get("label", node_id).replace("\n", "<br>")

        if status == "verified":
            fill = palette["green"]
            border = palette["text"]
        elif status in {"conflicting", "unverified"}:
            fill = palette["amber"]
            border = palette["text"]
        elif status == "missing":
            fill = palette["grey"]
            border = palette["border"]
        elif status == "policy":
            rule_key = node_id.replace("policy:", "")
            passed = policy_map.get(rule_key, True)
            fill = palette["accent"]
            border = palette["green"] if passed else palette["red"]
            raw_label = f"{'✓' if passed else '✕'} {raw_label}"
        elif status == "decision":
            if final_status == "APPROVE":
                fill = palette["green"]
            elif final_status == "MANUAL_REVIEW":
                fill = palette["amber"]
            else:
                fill = palette["red"]
            border = palette["text"]
            raw_label = f"Decision:<br>{final_status}"
        else:
            fill = palette["grey"]
            border = palette["border"]

        node_x.append(x)
        node_y.append(y)
        node_colors.append(fill)
        node_borders.append(border)
        node_labels.append(raw_label)
        node_hover.append(f"{node_id} (status: {status})")

    fig.add_trace(
        go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            marker=dict(
                size=34,
                color=node_colors,
                line=dict(width=2.5, color=node_borders),
            ),
            text=node_labels,
            textposition="bottom center",
            textfont=dict(size=12, color=palette["text"]),
            hoverinfo="text",
            hovertext=node_hover,
            showlegend=False,
        )
    )

    fig.update_layout(
        height=540,
        margin=dict(l=40, r=40, t=35, b=55),
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=True,
            tickvals=[0.0, 1.0, 2.0],
            ticktext=["Evidence & Inputs", "Policy Checks", "Final Decision"],
            tickfont=dict(size=13, color=palette["text_muted"]),
            range=[-0.35, 2.35],
        ),
        yaxis=dict(
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            range=[-0.22, 1.18],
        ),
    )

    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def render_evidence_graph(theme_mode: str = "dark") -> None:
    """Render the Evidence & Decision Graph page."""
    page_header(
        "Evidence & Decision Graph",
        "Trace how each piece of evidence supports or contradicts policy rules leading to the final decision.",
    )

    if "case" not in st.session_state or "audit" not in st.session_state:
        empty_state(
            "No graph available",
            "Evaluate a case on the New Case page to build its evidence-to-decision lineage graph.",
            icon="○",
        )
        return

    evidence = st.session_state.evidence
    audit = st.session_state.audit
    decision = st.session_state.decision
    missing = check_missing_information(evidence, REQUIRED_FIELDS)

    overridden = bool(audit.notes and "MANUAL_REVIEW" in audit.notes)
    final_status = "MANUAL_REVIEW" if overridden else decision.get("decision", "UNKNOWN")

    graph = build_evidence_graph(
        case_id=st.session_state.case_id,
        evidence=evidence,
        policy_checks=audit.policy_checks,
        decision=decision,
        missing_fields=missing,
    )

    # Legend bar
    st.markdown(
        '<div class="tc-legend">'
        '<span class="tc-legend-item"><span class="tc-dot tc-dot-green"></span> Verified / Approve / Supports</span>'
        '<span class="tc-legend-item"><span class="tc-dot tc-dot-amber"></span> Conflicting / Unverified / Manual Review</span>'
        '<span class="tc-legend-item"><span class="tc-dot tc-dot-red"></span> Contradicts / Failed / Reject</span>'
        '<span class="tc-legend-item"><span class="tc-dot tc-dot-grey"></span> Missing Input</span>'
        '<span class="tc-legend-item"><span class="tc-dot tc-dot-teal"></span> Policy Rule / Requires</span>'
        "</div>",
        unsafe_allow_html=True,
    )

    renderer = st.radio(
        "Graph Renderer",
        ["Interactive Layered Graph (Plotly)", "Matplotlib (Static)", "PyVis (Physics HTML)"],
        horizontal=True,
    )

    if renderer == "Interactive Layered Graph (Plotly)":
        policy_map = {pc.rule_name: pc.passed for pc in audit.policy_checks}
        _render_plotly_dag(graph, final_status=final_status, policy_map=policy_map, theme_mode=theme_mode)
    elif renderer == "Matplotlib (Static)":
        fig = draw_graph_matplotlib(graph)
        st.pyplot(fig)
    else:
        html_str = render_graph_pyvis(graph)
        components.html(html_str, height=600, scrolling=True)
