"""Page 3: Municipal Knowledge Base Management, Document Ingestion & Inquiry Simulator."""

import pandas as pd
import streamlit as st

from src.inquiry_engine import handle_citizen_inquiry
from src.kb_ingestion import parse_uploaded_kb_files
from src.sample_civic_data import SYNTHETIC_INQUIRY_BENCHMARK
from src.vector_store import (
    DEPARTMENTS,
    delete_kb_article,
    list_kb_articles,
    log_civic_event,
    save_kb_articles,
)

st.caption(
    "Upload department policy documents (PDF, TXT, MD, CSV, JSON, ZIP) into ChromaDB, publish structured KB guidance, "
    "or run the live multi-channel Q&A benchmark simulation."
)

# 1. Ingestion & Simulator Hub
with st.container(border=True):
    mode = st.segmented_control(
        "Knowledge & simulation action",
        options=["Upload KB files / ZIP", "Author new policy article", "Run Q&A simulation batch"],
        default="Upload KB files / ZIP",
        key="civic_kb_mode",
    )

    if mode == "Upload KB files / ZIP":
        u_dept, u_file_col, u_btn_col = st.columns([1.2, 2.5, 1.3], vertical_alignment="bottom")
        dept_override = u_dept.selectbox(
            "Target department",
            options=["Auto-Detect", "Social Services", "Housing", "Permits"],
            key="civic_kb_upload_dept",
        )
        up_files = u_file_col.file_uploader(
            "Upload municipal KB guides (PDF, TXT, MD, CSV, JSON, ZIP)",
            type=["pdf", "txt", "md", "csv", "json", "zip"],
            accept_multiple_files=True,
            key="civic_kb_uploader",
        )
        sub_up = u_btn_col.button(
            "Index into ChromaDB",
            type="primary",
            icon=":material/upload_file:",
            width="stretch",
            disabled=not up_files,
            key="civic_kb_upload_btn",
        )
        if up_files and sub_up:
            try:
                parsed = parse_uploaded_kb_files(up_files, default_department=dept_override)
                count = save_kb_articles(parsed)
                log_civic_event("KB_INGESTED", "IT Staff", f"Upload({count})", {"count": count})
                st.success(f"Indexed **{count}** municipal policy article(s) into ChromaDB.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    elif mode == "Author new policy article":
        with st.form("civic_kb_author_form", border=False):
            a1, a2, a3 = st.columns([1.2, 1.3, 0.8])
            new_dept = a1.selectbox("Department", options=["Social Services", "Housing", "Permits"])
            new_cat = a2.text_input("Category", value="Citizen Guidance")
            new_sla = int(a3.number_input("SLA (hours)", min_value=4, max_value=168, value=24))
            new_title = st.text_input("Policy title", placeholder="e.g. Municipal Winter Heating Emergency Grant")
            new_body = st.text_area("Policy content & eligibility rules", height=110)
            if st.form_submit_button("Publish KB article to ChromaDB", type="primary", icon=":material/add_circle:"):
                if not new_title.strip() or not new_body.strip():
                    st.warning("Both policy title and content are required.")
                else:
                    save_kb_articles([{
                        "department": new_dept,
                        "category": new_cat.strip() or "Citizen Guidance",
                        "title": new_title.strip(),
                        "content": new_body.strip(),
                        "sla_hours": new_sla,
                    }])
                    log_civic_event("KB_PUBLISHED", "Department Manager", new_title[:60], {"department": new_dept})
                    st.success("Published article to ChromaDB.")
                    st.rerun()

    else:
        st.caption(
            "Simulates 8 diverse citizen inquiries across Web Portal, Mobile App, and Voice Transcripts (including PII "
            "redaction, urgent eviction/shut-off escalations, and repeat-contact routing) and writes results to CRM & Audit logs."
        )
        if st.button("Run 8-inquiry Q&A simulation", type="primary", icon=":material/play_arrow:", key="civic_run_sim"):
            with st.status("Simulating multi-channel citizen triage...", expanded=True) as box:
                escalated_n = 0
                for idx, item in enumerate(SYNTHETIC_INQUIRY_BENCHMARK, start=1):
                    box.write(f"Triaging inquiry {idx}/{len(SYNTHETIC_INQUIRY_BENCHMARK)} ({item['channel']})...")
                    res = handle_citizen_inquiry(
                        item["inquiry"],
                        channel=item["channel"],
                        use_ai=False,
                        is_repeat_contact=item["is_repeat_contact"],
                        persist_case=True,
                    )
                    if res["case"]["escalated"]:
                        escalated_n += 1
                box.update(
                    label=f"Simulated {len(SYNTHETIC_INQUIRY_BENCHMARK)} inquiries ({escalated_n} escalated to CRM)",
                    state="complete",
                    expanded=False,
                )
            st.success("Simulation complete! Inspect results in **CRM Queue & Escalations** and **Monitoring & Audit**.")

# 2. Knowledge Base Directory
with st.container(border=True):
    d_hdr, d_flt = st.columns([2.5, 1.3], vertical_alignment="bottom")
    d_hdr.markdown("**Indexed municipal knowledge base (`civic_kb`)**")
    kb_dept = d_flt.selectbox("Department filter", options=list(DEPARTMENTS), key="civic_kb_dir_dept")

    articles = list_kb_articles(department=kb_dept)
    if articles:
        kb_rows = [
            {
                "KB ID": a.get("kb_id"),
                "Department": a.get("department"),
                "Category": a.get("category"),
                "Title": a.get("title"),
                "SLA (hrs)": a.get("sla_hours"),
                "Effective": a.get("effective_date"),
            }
            for a in articles
        ]
        st.dataframe(
            pd.DataFrame(kb_rows),
            hide_index=True,
            alt="Municipal knowledge base articles indexed in ChromaDB across departments",
        )
        with st.expander("Remove a KB article", on_change="rerun", key="civic_kb_del_exp") as del_exp:
            if del_exp.open:
                pick_id = st.selectbox(
                    "Select article to remove",
                    options=[a["kb_id"] for a in articles],
                    format_func=lambda kid: next((f"{a['kb_id']} — {a['title']}" for a in articles if a["kb_id"] == kid), kid),
                    key="civic_kb_del_pick",
                )
                if st.button("Delete selected article", icon=":material/delete:", key="civic_kb_del_btn"):
                    delete_kb_article(pick_id)
                    log_civic_event("KB_DELETED", "IT Staff", pick_id)
                    st.rerun()
    else:
        st.info("No KB articles indexed for this department yet.")
