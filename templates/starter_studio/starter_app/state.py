"""Reactive state for __TITLE__ using shared `core/` utilities."""

import pydantic
import reflex as rx

from core.llm import LLMClient
from core.reporting import build_pdf_report


class ChatEntry(pydantic.BaseModel):
    role: str = "assistant"
    content: str = ""


class StarterStudioState(rx.State):
    active_tab: str = "overview"
    search_query: str = ""
    use_ai: bool = True
    chat_input: str = ""
    chat_busy: bool = False
    messages: list[ChatEntry] = []

    @rx.var
    def is_tab_overview(self) -> bool:
        return self.active_tab == "overview"

    @rx.var
    def is_tab_assistant(self) -> bool:
        return self.active_tab == "assistant"

    @rx.event
    def set_active_tab(self, tab: str) -> None:
        self.active_tab = tab

    @rx.event
    def set_search_query(self, val: str) -> None:
        self.search_query = val

    @rx.event
    def toggle_use_ai(self, val: bool) -> None:
        self.use_ai = bool(val)

    @rx.event
    def set_chat_input(self, val: str) -> None:
        self.chat_input = val

    @rx.event
    def run_quick_search(self) -> None:
        self.active_tab = "assistant"

    @rx.event
    def ask_assistant(self, preset: str = "") -> None:
        q = (preset or self.chat_input or "").strip()
        if not q:
            return
        self.chat_input = ""
        msgs = list(self.messages)
        msgs.append(ChatEntry(role="user", content=q))
        llm = LLMClient()
        reply = llm.generate(q) if self.use_ai else f"Demo response for: {q}"
        msgs.append(ChatEntry(role="assistant", content=reply))
        self.messages = msgs

    @rx.event
    def export_pdf(self):
        pdf_bytes = build_pdf_report(
            title="__TITLE__ Summary",
            sections=[{"heading": "Overview", "body": "__SUBTITLE__"}],
        )
        return rx.download(data=pdf_bytes, filename="__STUDIO_ID___report.pdf")
