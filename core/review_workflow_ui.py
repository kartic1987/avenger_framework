from typing import Any, Callable, Sequence

import pandas as pd
import streamlit as st

DEFAULT_STATUS_STYLES: dict[str, tuple[str, str]] = {
    "PENDING_VERIFICATION": ("Pending Verification", "#2563eb"),
    "RETURNED_FOR_REPROCESSING": ("Returned For Clarification", "#d97706"),
    "APPROVED": ("Approved", "#16a34a"),
    "REJECTED": ("Rejected", "#dc2626"),
}

EDITABLE_RESUBMIT_STATUSES = frozenset({"RETURNED_FOR_REPROCESSING"})


def is_record_editable(record: dict[str, Any] | None) -> bool:
    """Return True when creating a new record or modifying one returned for clarification."""
    if record is None:
        return True
    return record.get("status") in EDITABLE_RESUBMIT_STATUSES


def status_badge_label(
    status: str,
    status_styles: dict[str, tuple[str, str]] | None = None,
) -> str:
    styles = status_styles or DEFAULT_STATUS_STYLES
    if status in styles:
        return styles[status][0]
    return status.replace("_", " ").title()


def render_status_banner(
    status: str,
    comment: str = "",
    reviewed_by: str = "",
    status_styles: dict[str, tuple[str, str]] | None = None,
) -> None:
    """Render a color-coded Streamlit status banner with optional reviewer comment."""
    label = status_badge_label(status, status_styles=status_styles)
    reviewer_note = f" ({reviewed_by})" if reviewed_by else ""
    body = f"**Status: {label}**"
    if comment:
        body += f" — {comment}"

    if status == "APPROVED":
        st.success(f"{body}{reviewer_note}")
    elif status == "REJECTED":
        st.error(f"{body}{reviewer_note}")
    elif status == "RETURNED_FOR_REPROCESSING":
        st.warning(f"{body}{reviewer_note}")
    else:
        st.info(f"{body}{reviewer_note}")


def _on_id_click(state_key: str, click_key: str, row_ids: Sequence[str]) -> None:
    click = st.session_state.get(click_key)
    if not click:
        return
    label = click.get("label") if isinstance(click, dict) else getattr(click, "label", None)
    row_idx = click.get("row") if isinstance(click, dict) else getattr(click, "row", None)
    if label:
        st.session_state[state_key] = label
    elif row_idx is not None and 0 <= int(row_idx) < len(row_ids):
        st.session_state[state_key] = row_ids[int(row_idx)]


def render_queue_dashboard(
    records: Sequence[dict[str, Any]],
    row_builder: Callable[[dict[str, Any]], dict[str, Any]],
    id_column: str,
    status_column: str,
    key_prefix: str,
    alt_text: str,
    status_styles: dict[str, tuple[str, str]] | None = None,
    id_field: str = "application_id",
    status_field: str = "status",
) -> str | None:
    """Render a reusable workflow queue table with clickable ID links and color-coded status badges."""
    styles = status_styles or DEFAULT_STATUS_STYLES
    state_key = f"{key_prefix}_selected_id"
    click_key = f"{key_prefix}_id_click"

    if not records:
        return None

    rows: list[dict[str, Any]] = []
    row_ids: list[str] = []
    for rec in records:
        rec_id = str(rec.get(id_field, ""))
        rec_status = str(rec.get(status_field, ""))
        row_ids.append(rec_id)
        row = row_builder(rec)
        row[id_column] = rec_id
        row[status_column] = [rec_status] if rec_status else []
        rows.append(row)

    # Clear stale selection if the selected record is no longer in the filtered list
    current_selected = st.session_state.get(state_key)
    if current_selected and current_selected not in row_ids:
        current_selected = None
        st.session_state[state_key] = None

    status_options = list(styles.keys())
    for rec in records:
        st_val = str(rec.get(status_field, ""))
        if st_val and st_val not in status_options:
            status_options.append(st_val)
    status_colors = [styles[opt][1] if opt in styles else "#64748b" for opt in status_options]

    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        hide_index=True,
        alt=alt_text,
        column_config={
            id_column: st.column_config.ButtonColumn(
                id_column,
                type="tertiary",
                help="Click to open details",
                on_click=_on_id_click,
                args=(state_key, click_key, row_ids),
                key=click_key,
            ),
            status_column: st.column_config.MultiselectColumn(
                status_column,
                options=status_options,
                color=status_colors,
                format_func=lambda val: status_badge_label(val, status_styles=styles),
            ),
        },
    )
    return st.session_state.get(state_key)


def render_review_decision_panel(
    record_id: str,
    existing_comment: str,
    key_prefix: str,
    on_approve: Callable[[str], None],
    on_return: Callable[[str], None],
    on_reject: Callable[[str], None],
    current_status: str = "",
    hide_actions_on_statuses: Sequence[str] = ("APPROVED",),
    extra_controls: Callable[[], None] | None = None,
    comment_placeholder: str = "Add verification notes, reasons for approval/rejection, or instructions for user clarification...",
) -> None:
    """Render a reusable reviewer decision panel (Approve / Send Back / Reject) unless finalized."""
    if current_status in hide_actions_on_statuses:
        st.info(
            f"This request is **{status_badge_label(current_status)}**. "
            "Approval, rejection, and clarification actions are no longer available."
        )
        return

    st.markdown("### Reviewer Decision")
    nonce_key = f"{key_prefix}_comment_nonce_{record_id}"
    nonce = int(st.session_state.get(nonce_key, 0))

    with st.container(border=True):
        if extra_controls is not None:
            extra_controls()

        comment = st.text_area(
            "Review Comment",
            value="",
            placeholder=comment_placeholder,
            key=f"{key_prefix}_comment_{record_id}_{nonce}",
        )
        c1, c2, c3 = st.columns(3)
        if c1.button("Approve", type="primary", key=f"{key_prefix}_approve_{record_id}"):
            on_approve(comment.strip() or "Approved after verification.")
            st.session_state[nonce_key] = nonce + 1
            st.rerun()

        if c2.button("Send Back for Clarification", key=f"{key_prefix}_return_{record_id}"):
            if not comment.strip():
                st.error("Please enter a comment explaining what needs clarification or modification.")
            else:
                on_return(comment.strip())
                st.session_state[nonce_key] = nonce + 1
                st.rerun()

        if c3.button("Reject", key=f"{key_prefix}_reject_{record_id}"):
            if not comment.strip():
                st.error("Please enter a rejection reason in the comment box.")
            else:
                on_reject(comment.strip())
                st.session_state[nonce_key] = nonce + 1
                st.rerun()
