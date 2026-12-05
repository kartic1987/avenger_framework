"""Page 3: Interactive Biomedical Knowledge Graph & Publication/Target Analytics."""

from collections import Counter

import pandas as pd
import streamlit as st

from src.insight_engine import build_biomed_graph
from src.vector_store import list_papers

papers = list_papers()
if not papers:
    st.info("No papers indexed yet. Ingest papers from **Ingest & literature library** first.")
    st.stop()

st.caption(
    "Explore relationships connecting scientific articles, compounds, biological targets/biomarkers, and disease indications. "
    "Click any node to drill into linked studies and evidence quotes."
)

# 1. Interactive ECharts Force-Directed Biomedical Graph
graph = build_biomed_graph(papers)
nodes = graph["nodes"]
links = graph["links"]
categories = graph["categories"]

with st.container(border=True):
    st.subheader("Target · Compound · Disease co-occurrence graph", icon=":material/hub:")
    if not nodes:
        st.warning("No biomedical entities extracted yet.")
    else:
        chart_option = {
            "tooltip": {"trigger": "item"},
            "legend": [{"data": categories, "top": 4}],
            "series": [
                {
                    "type": "graph",
                    "layout": "force",
                    "roam": True,
                    "selectedMode": "single",
                    "label": {"show": True, "position": "right", "fontSize": 11},
                    "edgeSymbol": ["none", "arrow"],
                    "edgeSymbolSize": [4, 8],
                    "force": {"repulsion": 280, "edgeLength": [70, 140], "gravity": 0.14},
                    "categories": [{"name": c} for c in categories],
                    "data": nodes,
                    "links": links,
                    "emphasis": {"focus": "adjacency", "lineStyle": {"width": 3}},
                }
            ],
        }
        ev = st.echarts_chart(
            chart_option,
            height=460,
            on_select="rerun",
            key="ls_biomed_graph",
            alt="Force-directed biomedical graph linking papers, compounds, biological targets, and disease indications",
        )

        selected_node = None
        if ev and getattr(ev, "selection", None):
            for grp in (getattr(ev.selection, "selected", None) or []):
                dtype = grp.get("data_type", "node") if isinstance(grp, dict) else getattr(grp, "data_type", "node")
                if dtype == "node":
                    indices = grp.get("data_indices", []) if isinstance(grp, dict) else getattr(grp, "data_indices", [])
                    if indices and 0 <= indices[0] < len(nodes):
                        selected_node = nodes[indices[0]]
                        break

        if selected_node:
            nid = selected_node["id"]
            nname = selected_node["name"]
            matched_papers = [
                p for p in papers
                if f"PAPER:{p['paper_id']}" == nid
                or nname.lower() in [c.lower() for c in (p.get("experimental") or {}).get("compounds", [])]
                or nname.lower() in [t.lower() for t in (p.get("experimental") or {}).get("targets_biomarkers", [])]
                or nname.lower() in [d.lower() for d in (p.get("experimental") or {}).get("diseases", [])]
            ]
            with st.container(border=True):
                st.markdown(f"**Linked studies for `{nname}` ({len(matched_papers)})**")
                for mp in matched_papers:
                    exp = mp.get("experimental") or {}
                    st.markdown(f"- **`{mp['paper_id']}`** — *{mp['title']}* ({exp.get('study_type')})")
                    if exp.get("evidence_quote"):
                        st.caption(f'Evidence: "{exp["evidence_quote"]}"')
        else:
            st.caption("Tip: Click any compound, target, disease, or paper node above to inspect linked studies.")

# 2. Study Type & Target Frequency Analytics
c1, c2 = st.columns(2)
with c1:
    with st.container(border=True):
        st.markdown("**Distribution by study type**")
        st_counts = Counter((p.get("experimental") or {}).get("study_type", "Article") for p in papers)
        st_df = pd.DataFrame([{"Study Type": k, "Papers": v} for k, v in st_counts.items()])
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": st_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "minInterval": 1},
                "series": [{"type": "bar", "encode": {"x": "Study Type", "y": "Papers"}, "itemStyle": {"borderRadius": [6, 6, 0, 0]}}],
            },
            height=260,
            alt="Bar chart showing count of indexed papers by clinical or preclinical study type",
        )

with c2:
    with st.container(border=True):
        st.markdown("**Top mentioned targets, biomarkers & compounds**")
        entity_counts: Counter[str] = Counter()
        for p in papers:
            exp = p.get("experimental") or {}
            for item in set(exp.get("targets_biomarkers", []) + exp.get("compounds", [])):
                entity_counts[item] += 1
        ent_df = pd.DataFrame([{"Entity": k, "Mentions": v} for k, v in entity_counts.most_common(10)])
        if not ent_df.empty:
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "dataset": {"source": ent_df},
                    "xAxis": {"type": "value", "minInterval": 1},
                    "yAxis": {"type": "category", "inverse": True},
                    "series": [{"type": "bar", "encode": {"x": "Mentions", "y": "Entity"}, "itemStyle": {"borderRadius": [0, 6, 6, 0]}}],
                },
                height=260,
                alt="Top targets, biomarkers, and compounds ranked by number of paper mentions",
            )
        else:
            st.caption("No targets or compounds extracted yet.")
