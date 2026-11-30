"""Page 3: Interactive Dependency Graph (ECharts) & Mermaid Architecture Diagrams."""

import pandas as pd
import streamlit as st

bundle = st.session_state.get("active_bundle")
if not bundle:
    st.info("No repository loaded yet. Head to **Ingest & overview** to analyze a repository.")
    st.stop()

dep_graph = bundle.get("dependency_graph", {})
nodes = dep_graph.get("nodes", [])
edges = dep_graph.get("edges", [])
diagrams = bundle.get("diagrams", {})
module_docs = bundle.get("module_docs", {})
ws_id = bundle.get("workspace_id", "")

st.caption(
    f"Explore cross-language calls, imports, copybooks, and database table dependencies across **{bundle.get('repo_name')}**. "
    "Drag nodes, zoom in/out, or click any node to inspect upstream callers and downstream impact."
)

# 1. Interactive ECharts Force-Directed Dependency Graph
categories_list = sorted({n.get("category", "Other") for n in nodes})
cat_index = {c: idx for idx, c in enumerate(categories_list)}

echarts_nodes = []
for n in nodes:
    degree = sum(1 for e in edges if e["source"] == n["id"] or e["target"] == n["id"])
    size = min(44, max(16, 14 + degree * 5))
    echarts_nodes.append({
        "name": n["label"],
        "id": n["id"],
        "value": n["loc"],
        "symbolSize": size,
        "category": cat_index.get(n.get("category", "Other"), 0),
        "draggable": True,
    })

echarts_links = [
    {
        "source": e["source"],
        "target": e["target"],
        "value": e["relation"].replace("_", " "),
        "lineStyle": {"curveness": 0.14},
    }
    for e in edges
]

with st.container(border=True):
    st.subheader("Interactive cross-module dependency graph", icon=":material/hub:")
    if not echarts_nodes:
        st.warning("No dependency graph nodes detected for this repository.")
    else:
        chart_option = {
            "tooltip": {"trigger": "item"},
            "legend": [{"data": categories_list, "top": 4}],
            "series": [
                {
                    "type": "graph",
                    "layout": "force",
                    "roam": True,
                    "selectedMode": "single",
                    "label": {"show": True, "position": "right", "fontSize": 11},
                    "edgeSymbol": ["none", "arrow"],
                    "edgeSymbolSize": [4, 9],
                    "force": {"repulsion": 320, "edgeLength": [80, 160], "gravity": 0.12},
                    "categories": [{"name": c} for c in categories_list],
                    "data": echarts_nodes,
                    "links": echarts_links,
                    "emphasis": {"focus": "adjacency", "lineStyle": {"width": 3}},
                }
            ],
        }
        graph_event = st.echarts_chart(
            chart_option,
            height=460,
            on_select="rerun",
            key=f"dep_graph_{ws_id}",
            alt="Interactive force-directed cross-language dependency graph connecting Java, COBOL, PL/SQL modules and database tables",
        )

        selected_node_id = None
        if graph_event and getattr(graph_event, "selection", None):
            sel_groups = getattr(graph_event.selection, "selected", None) or []
            for grp in sel_groups:
                dtype = grp.get("data_type", "node") if isinstance(grp, dict) else getattr(grp, "data_type", "node")
                if dtype == "node":
                    indices = grp.get("data_indices", []) if isinstance(grp, dict) else getattr(grp, "data_indices", [])
                    if indices and 0 <= indices[0] < len(nodes):
                        selected_node_id = nodes[indices[0]]["id"]
                        break

        if selected_node_id:
            node_info = next((n for n in nodes if n["id"] == selected_node_id), None)
            inbound = [e for e in edges if e["target"] == selected_node_id]
            outbound = [e for e in edges if e["source"] == selected_node_id]
            with st.container(border=True):
                st.markdown(f"**Impact analysis for `{selected_node_id}`** ({node_info.get('category') if node_info else ''})")
                if selected_node_id in module_docs:
                    st.write(module_docs[selected_node_id].get("summary", ""))
                i1, i2 = st.columns(2)
                i1.markdown(f"**Upstream callers / dependents ({len(inbound)})**")
                i1.caption("\n".join(f"- `{e['source']}` ({e['relation']})" for e in inbound) or "None")
                i2.markdown(f"**Downstream targets / tables ({len(outbound)})**")
                i2.caption("\n".join(f"- `{e['target']}` ({e['relation']})" for e in outbound) or "None")
        else:
            st.caption("Tip: Click any node in the graph above to inspect upstream callers and downstream impact.")

# 2. Mermaid Architecture & Sequence Diagrams
st.space("small")
view_diag = st.segmented_control(
    "Diagram view",
    options=["System component architecture", "Cross-tier execution flow", "Raw edge table"],
    default="System component architecture",
    key="diag_view_selector",
)

if view_diag == "System component architecture":
    with st.container(border=True):
        arch_code = diagrams.get("architecture_mermaid", "")
        if arch_code:
            st.mermaid_chart(arch_code, alt="System component architecture across legacy languages and database tables")
        with st.expander("Mermaid diagram source", on_change="rerun", key="exp_arch_src") as exp_a:
            if exp_a.open:
                st.code(arch_code, language="mermaid")

elif view_diag == "Cross-tier execution flow":
    with st.container(border=True):
        seq_code = diagrams.get("sequence_mermaid", "")
        if seq_code:
            st.mermaid_chart(seq_code, alt="Cross-tier execution sequence diagram across application and database layers")
        with st.expander("Mermaid sequence source", on_change="rerun", key="exp_seq_src") as exp_s:
            if exp_s.open:
                st.code(seq_code, language="mermaid")

else:
    with st.container(border=True):
        if edges:
            edge_df = pd.DataFrame(edges).rename(columns={"source": "Source Module", "relation": "Relationship", "target": "Target Module / Table"})
            st.dataframe(edge_df, hide_index=True, alt="Extracted dependency relationships across files and database tables")
        else:
            st.caption("No dependency edges extracted.")
