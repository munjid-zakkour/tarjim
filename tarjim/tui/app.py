"""Tarjim terminal UI (Textual) — the third front end over the same core."""
from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Footer, Header, Input

from ..i18n import Translator
from ..store import Store
from .worker import spawn_download


class TarjimTUI(App):
    CSS = """
    #bar { height: 3; padding: 0 1; }
    #url { width: 1fr; }
    #go { width: 16; margin-left: 1; }
    DataTable { height: 1fr; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("c", "cancel", "Cancel"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, db_path=None, out_dir: str = ".", locale: str = "en", orch_factory=None):
        super().__init__()
        self.db_path = db_path
        self.out_dir = out_dir
        self.tr = Translator(locale)
        self.orch_factory = orch_factory
        self.cancels: dict[str, object] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="bar"):
            yield Input(placeholder=self.tr.t("field.url_placeholder"), id="url")
            yield Button(self.tr.t("action.download"), id="go", variant="primary")
        yield DataTable(id="jobs", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Tarjim  ترجِم"
        table = self.query_one("#jobs", DataTable)
        table.add_columns("ID", "State", "%", "URL")
        self.set_interval(1.0, self.refresh_jobs)
        self.refresh_jobs()

    def refresh_jobs(self) -> None:
        table = self.query_one("#jobs", DataTable)
        table.clear()
        with Store(self.db_path) as st:
            for j in st.list():
                table.add_row(j.id[:8], self.tr.t(f"state.{j.state.value}"),
                              str(int(j.progress)), j.url[:60], key=j.id)

    def _add(self, url: str) -> None:
        url = (url or "").strip()
        if not url:
            return
        try:
            job_id, cancel, _thread = spawn_download(self.db_path, self.out_dir, url, self.orch_factory)
        except Exception as e:  # noqa: BLE001 (unsafe/invalid url)
            self.notify(str(e), severity="error")
            return
        self.cancels[job_id] = cancel
        self.query_one("#url", Input).value = ""
        self.refresh_jobs()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "go":
            self._add(self.query_one("#url", Input).value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._add(event.value)

    def action_refresh(self) -> None:
        self.refresh_jobs()

    def action_cancel(self) -> None:
        table = self.query_one("#jobs", DataTable)
        if table.row_count == 0:
            return
        try:
            key = table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
        except Exception:  # noqa: BLE001
            return
        ev = self.cancels.get(key)
        if ev:
            ev.set()
            self.notify("canceling…")


def run(db_path=None, out_dir: str = ".", locale: str = "en") -> None:
    TarjimTUI(db_path=db_path, out_dir=out_dir, locale=locale).run()
