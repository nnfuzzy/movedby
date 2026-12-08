"""The playground's window (PySide6): a state, one question, three judges side by side, the desk a click away.

    the place      where the case file lies; nothing is asked or fetched before it has one
    two tabs       "The state": a JSON object on the left (pasted, or opened from a file), the
                   news that goes into it on the right, a table of items with a tick each; an
                   item dated after the as-of day is listed and cannot be ticked.
                   "The question": one typed question (yes/no, choice, score) on the left, the
                   request each judge is sent for it on the right
    one line       what the case holds, whichever tab is open
    the judges     always on screen under the tabs. One row a judge: `movedby compare`'s table,
                   cell for cell. "Ask once" is one call a judge, "The floors" the same request
                   again and in other orders
    the desk       the case in the reading desk, for one judge: what moved its answer

Nothing has to be scrolled to: the window opens no larger than the screen has room for, the
tabs take what the judges' pane leaves, and a table or a box that holds more than fits
scrolls inside itself. The window cannot be made smaller than its layout needs.

Everything shown is `movedby.play.draft`'s and `movedby.play.model`'s; this module draws it
and adds the buttons. Opening, importing, pasting, ticking and typing ask nothing. Three
buttons ask, and each says what a click asks: "Ask once" and "The floors" carry their quote
(`movedby.play.draft.pay_label`), "Fetch" names its one request. A click on a pay button whose
quote is no longer the case's shows the new quote and asks nothing. A run goes on a thread of
its own; Stop, or closing the window, ends it as `stop` does everywhere in the library. There
is no field for a key: keys are read from the environment, and a judge or a provider without
its key cannot be chosen.

This window names no fact. What moved an answer is the desk's work, under the desk's rules.
"""

import json
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from movedby.desk import window as desk_window
from movedby.desk.model import read
from movedby.desk.window import MARGIN, ROW, Desk, face, fit, label, scheme, sheet, table
from movedby.judges import Judge
from movedby.ledger import load
from movedby.play import draft as drafts
from movedby.play import news, sources
from movedby.play.draft import KINDS, VENDORS, Draft
from movedby.play.model import COLUMNS, Row, cells, compare
from movedby.report import problem_text
from movedby.result import Err, Ok
from movedby.target import named
from movedby.theme import HOUSE, Theme

TICK = 150  # milliseconds between two looks at a run
TYPED = 250  # milliseconds after the last key before the question's fields are taken in
ITEM_COLUMNS = ("", "published", "dated by", "source", "title")
OPENS = (1360, 900)  # the size the window opens at, where the screen has the room
EDGE = 12  # pixels over the title and under the desk's row
INSET = 12  # pixels around a tab's content
BLOCKED = "after the as-of date"
NO_PLACE = ("The case has no place yet: nothing is written, and nothing can be asked or fetched. "
            "Save as… gives it one.")
ASKS = ("Nothing is asked until a button is pressed. A pay button asks the calls its label names, each judge "
        "under the case's budget. Keys are read from the environment.")
CHANGED = ("The case changed since this quote was made: the button now shows the new one. Click again to ask.")
NO_NEWS = "No news was fetched for this case. Fetched items are listed here with a tick each."
NAMES_NOTHING = "This table names no fact. What moved an answer is the desk's work."
STATE_HELP = ("A JSON object. Paste one and take it, or open a file: a bare state, or a movedby case file "
              "with its facts, question and plan.")
CRITERIA_HELP = ("A choice: one line an option, as `option: what it means`. A score: one line a level, the "
                 "lowest first. A yes/no needs none.")

OPEN: list["Play"] = []  # the windows `run` opened, so they are not collected while they are on screen


def more(theme: Theme) -> str:
    """What the playground's fields need on top of the desk's style, from the theme's tokens."""
    return f"""
        QLineEdit, QPlainTextEdit {{ background: {theme.paper}; border: 1px solid {theme.hairline};
                                     padding: 4px 6px; }}
        QLineEdit:disabled, QPlainTextEdit:disabled {{ color: {theme.quiet}; }}
        QPlainTextEdit#mono {{ font-family: "Menlo", "DejaVu Sans Mono", monospace; font-size: 12px; }}
        QPushButton#plain {{ background: {theme.paper}; color: {theme.ink}; border: 1px solid {theme.ink}; }}
        QPushButton#plain:disabled {{ color: {theme.quiet}; border: 1px solid {theme.hairline}; }}
        QTabWidget::pane {{ border: 1px solid {theme.hairline}; }}
        QTabBar::tab {{ background: {theme.ground}; color: {theme.ink_soft}; padding: 5px 14px; border: none; }}
        QTabBar::tab:selected {{ background: {theme.paper}; color: {theme.ink};
                                 border-bottom: 2px solid {theme.ink}; }}
        QCheckBox:disabled {{ color: {theme.quiet}; }}
        QComboBox {{ min-width: 110px; }}
        QLabel#pane {{ font-family: "{face(theme.display, "serif")}"; font-size: 17px; }}
        QLabel#title {{ font-size: 21px; }}
        QLabel#by {{ padding-bottom: 5px; }}
    """


def put(out: QTableWidget, rows: Sequence[Sequence[str]]) -> None:
    """Set a table's cells in place. A row that is there keeps its items: a table can be filled from its own signal."""
    out.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, said in enumerate(row):
            item = out.item(r, c)
            if item is None:
                item = QTableWidgetItem()
                out.setItem(r, c, item)
            item.setText(said)


def field(name: str, hint: str = "", width: int | None = None) -> QLineEdit:
    out = QLineEdit()
    out.setObjectName(name)
    out.setPlaceholderText(hint)
    if width is not None:
        out.setFixedWidth(width)
    return out


def box(name: str, least: int, *, read_only: bool = False) -> QPlainTextEdit:
    """A box of text that takes the room its tab has, and never less than `least`."""
    out = QPlainTextEdit()
    out.setObjectName(name)
    out.setMinimumHeight(least)
    out.setReadOnly(read_only)
    return out


def button(said: str, name: str = "") -> QPushButton:
    out = QPushButton(said)
    out.setObjectName(name)
    return out


class Play(QMainWindow):
    """The window. `draft` is the case it holds now; the other attributes are its parts, as the tests read them.

    `judges` and `fetcher` are what a test puts in the vendors' and the providers' place.
    """

    def __init__(self, draft: Draft | None = None, theme: Theme = HOUSE, *,
                 judges: Mapping[str, Judge] | None = None,
                 fetcher: Callable = sources.fetch, workers: int = 8):
        super().__init__()
        self.draft = draft if draft is not None else drafts.blank()
        self.theme, self.fetcher, self.workers = theme, fetcher, workers
        self.given = dict(judges) if judges is not None else None
        self.judges: dict[str, Judge] = self.given if self.given is not None else drafts.judges(self.draft)
        self.running = False
        self.stoppable = False  # whether the run under way is one Stop can end between two calls
        self.filling = False  # the window is writing its own fields: their signals are not the reader's
        self.locked = False  # the first question is of a type the fields cannot hold
        self.halt = threading.Event()
        self.worker: threading.Thread | None = None
        self.outcome: object = None
        self.after: Callable[[object], None] | None = None
        self.before, self.to_ask = 0, 0
        self.trouble = ""  # why the question's fields are not the draft's
        self.last = ""  # what the last click has to say
        self.once: list[Row] = []
        self.floors: list[Row] = []
        self.clock = QTimer(self)
        self.clock.setInterval(TICK)
        self.clock.timeout.connect(self.tick)
        self.typing = QTimer(self)
        self.typing.setSingleShot(True)
        self.typing.setInterval(TYPED)
        self.typing.timeout.connect(self.apply)
        self.setWindowTitle("movedby · the playground")
        self.setStyleSheet(sheet(theme) + more(theme))
        self.build()
        self.show_draft()
        self.refresh()
        screen = self.screen()
        if screen is not None:  # no larger than the screen has room for: nothing is to be scrolled to
            room = screen.availableGeometry()
            self.resize(min(OPENS[0], room.width() - 20), min(OPENS[1], room.height() - 50))
        else:
            self.resize(*OPENS)

    # --- the page ------------------------------------------------------------------------------------------

    def build(self) -> None:
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(MARGIN, EDGE, MARGIN, EDGE)
        column.setSpacing(6)

        top = QHBoxLayout()
        self.title = label("The playground", "title")
        self.title.setWordWrap(False)
        top.addWidget(self.title)
        top.addSpacing(8)
        self.by = label(self.theme.signature, "by")  # who made the window, beside its name and above every judge
        self.by.setWordWrap(False)
        self.by.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        self.by.setVisible(bool(self.theme.signature))
        top.addWidget(self.by)
        top.addSpacing(18)
        self.place = label("", "note")
        top.addWidget(self.place, 1)
        self.open_button = button("Open…", "plain")
        self.open_button.clicked.connect(self.choose_open)
        self.save_button = button("Save as…", "plain")
        self.save_button.clicked.connect(self.choose_save)
        top.addWidget(self.open_button)
        top.addWidget(self.save_button)
        column.addLayout(top)

        self.pages = QTabWidget()
        self.pages.addTab(self.state_page(), "The state")
        self.pages.addTab(self.question_page(), "The question")
        column.addWidget(self.pages, 1)

        self.summary = label("", "note")
        column.addWidget(self.summary)
        self.judges_pane(column)

        self.note = label("", "bill")  # under everything, across the window
        whole = QWidget()
        both = QVBoxLayout(whole)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(0)
        both.addWidget(body, 1)
        both.addWidget(self.note)
        self.setCentralWidget(whole)
        self.editors: list[QWidget] = [
            self.state_text, self.take_button, self.open_button, self.save_button, self.provider, self.query,
            self.start, self.end, self.as_of, self.count, self.items, self.question_id, self.kind, self.option,
            self.instructions, self.criteria, self.desk_judge,
        ]

    def state_page(self) -> QWidget:
        """The first tab: the state as JSON on the left, the news that goes into it on the right."""
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(INSET, INSET, INSET, INSET)
        row.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(label(STATE_HELP, "note"))
        self.state_text = box("mono", 100)
        left.addWidget(self.state_text, 1)
        under = QHBoxLayout()
        self.take_button = button("Take this text as the state", "plain")
        self.take_button.clicked.connect(self.take)
        under.addWidget(self.take_button)
        under.addStretch(1)
        left.addLayout(under)

        right = QVBoxLayout()
        right.setSpacing(6)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        self.provider = QComboBox()
        for name in sources.SOURCES:
            missing = drafts.provider_needs(name)
            self.provider.addItem(name if missing is None else f"{name} (no key in the environment: {missing})", name)
        self.provider.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.provider.setMinimumContentsLength(9)
        self.provider.setMaximumWidth(150)
        self.provider.view().setMinimumWidth(420)  # the list says which key a provider lacks
        self.query = field("query", "what to search for")
        self.start = field("from", "YYYY-MM-DD", 110)
        self.end = field("to", "YYYY-MM-DD", 110)
        self.as_of = field("as of", "YYYY-MM-DD", 110)
        self.as_of.editingFinished.connect(self.regard)
        self.count = field("count", "", 50)
        self.count.setText("10")
        self.fetch_button = button("Fetch")
        self.fetch_button.clicked.connect(self.fetch)
        self.provider.currentIndexChanged.connect(lambda _: self.refresh())
        grid.addWidget(label("news from", "label"), 0, 0)
        grid.addWidget(label("query", "label"), 0, 1, 1, 4)
        grid.addWidget(self.provider, 1, 0)
        grid.addWidget(self.query, 1, 1, 1, 4)
        for c, (name, widget) in enumerate([("from", self.start), ("to", self.end), ("as of", self.as_of),
                                            ("count", self.count)]):
            grid.addWidget(label(name, "label"), 2, c)
            grid.addWidget(widget, 3, c)
        grid.addWidget(self.fetch_button, 3, 4, Qt.AlignmentFlag.AlignLeft)
        grid.setColumnStretch(4, 1)
        right.addLayout(grid)
        self.items = table(ITEM_COLUMNS, [])
        self.items.setMinimumHeight(ROW * 4 + 2)  # the header and three items; more scroll inside the table
        self.items.itemChanged.connect(self.tick_item)
        right.addWidget(self.items, 1)
        self.items_note = label("", "note")
        right.addWidget(self.items_note)

        row.addLayout(left, 2)
        row.addLayout(right, 3)
        return page

    def question_page(self) -> QWidget:
        """The second tab: the question on the left, the request each judge is sent for it on the right."""
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(INSET, INSET, INSET, INSET)
        row.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(4)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        self.question_id = field("question id", "the name its answer is read under")
        self.question_id.textEdited.connect(self.typed)
        self.kind = QComboBox()
        self.kind.addItems(list(KINDS))
        self.kind.currentIndexChanged.connect(self.typed)
        self.option = QComboBox()
        self.option.currentIndexChanged.connect(self.typed)
        self.option_label = label("target: the option", "label")
        for c, (above, below) in enumerate([(label("id", "label"), self.question_id),
                                            (label("type", "label"), self.kind),
                                            (self.option_label, self.option)]):
            grid.addWidget(above, 0, c)
            grid.addWidget(below, 1, c)
        grid.setColumnStretch(0, 1)
        left.addLayout(grid)
        left.addWidget(label("instructions", "label"))
        self.instructions = box("", 44)
        self.instructions.textChanged.connect(self.typed)
        left.addWidget(self.instructions, 2)
        left.addWidget(label("criteria", "label"))
        self.criteria = box("", 56)
        self.criteria.textChanged.connect(self.typed)
        left.addWidget(self.criteria, 3)
        left.addWidget(label(CRITERIA_HELP, "note"))
        self.more = label("", "note")
        left.addWidget(self.more)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addWidget(label("What each judge is sent, with every fact in the state", "label"))
        self.tabs = QTabWidget()
        self.sent: dict[str, QPlainTextEdit] = {}
        for name in self.judges:
            self.sent[name] = box("mono", 100, read_only=True)
            self.tabs.addTab(self.sent[name], name)
        right.addWidget(self.tabs, 1)

        row.addLayout(left, 1)
        row.addLayout(right, 1)
        return page

    def judges_pane(self, column: QVBoxLayout) -> None:
        """What is on screen whichever tab is open: the ticks, the table, the buttons that pay, the desk's row."""
        row = QHBoxLayout()
        heading = label("The judges", "pane")
        heading.setWordWrap(False)
        row.addWidget(heading)
        row.addSpacing(14)
        row.addWidget(label("ask", "label"))
        self.asked_of: dict[str, QCheckBox] = {}
        for name in self.judges:
            self.asked_of[name] = QCheckBox(name)
            self.asked_of[name].setChecked(drafts.needs(self.judges[name]) is None)
            self.asked_of[name].toggled.connect(lambda _: self.refresh())
            row.addWidget(self.asked_of[name])
        row.addSpacing(14)
        self.keys_note = label("", "note")  # which keys are missing: words that wrap, so they never widen the window
        row.addWidget(self.keys_note, 1)
        column.addLayout(row)
        self.table = table(COLUMNS, [])
        self.table.setToolTip(NAMES_NOTHING)
        column.addWidget(self.table)
        self.judge_notes = label("", "note")
        column.addWidget(self.judge_notes)
        row = QHBoxLayout()
        self.once_button = button("Ask once", "pay")
        self.once_button.clicked.connect(lambda: self.ask(floors=False))
        self.floors_button = button("The floors", "pay")
        self.floors_button.clicked.connect(lambda: self.ask(floors=True))
        self.stop_button = button("Stop", "stop")
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setVisible(False)
        self.counter = label("", "note")
        for widget in (self.once_button, self.floors_button, self.stop_button):
            row.addWidget(widget)
        row.addWidget(self.counter, 1)
        column.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label("the case's judge", "label"))
        self.desk_judge = QComboBox()
        self.desk_judge.addItems(list(self.judges))
        self.desk_judge.currentIndexChanged.connect(self.choose_judge)
        self.desk_button = button("Open the desk")
        self.desk_button.clicked.connect(self.open_desk)
        row.addWidget(self.desk_judge)
        row.addWidget(self.desk_button)
        self.desk_note = label("", "note")
        row.addWidget(self.desk_note, 1)
        column.addLayout(row)

    def show_draft(self) -> None:
        """Write the draft into the fields. Nothing here is the reader's doing, so no signal is acted on."""
        self.filling = True
        try:
            draft = self.draft
            state = draft.raw.get("state", {})
            self.state_text.setPlainText(json.dumps(state, indent=1, ensure_ascii=False))
            q = drafts.question(draft)
            self.locked = q.kind not in KINDS.values()
            self.question_id.setText(q.id)
            if not self.locked:
                self.kind.setCurrentIndex(list(KINDS.values()).index(q.kind))
            self.instructions.setPlainText(q.instructions)
            self.criteria.setPlainText(q.criteria)
            self.fill_option(q)
            self.fill_items()
            fetch = draft.fetch
            if fetch is not None:
                self.query.setText(fetch.query)
                self.start.setText(fetch.start)
                self.end.setText(fetch.end)
                self.as_of.setText(fetch.as_of)
                at = self.provider.findData(fetch.provider)
                if at >= 0 and drafts.provider_needs(fetch.provider) is None:
                    self.provider.setCurrentIndex(at)
            kind = draft.raw.get("judge", {}).get("kind") if isinstance(draft.raw.get("judge"), dict) else None
            if kind in self.judges:
                self.desk_judge.setCurrentText(str(kind))
        finally:
            self.filling = False

    def fill_option(self, q: drafts.Question) -> None:
        was = self.filling
        self.filling = True
        try:
            questions = self.draft.raw.get("questions", {})
            first = questions.get(q.id, {}) if isinstance(questions, dict) else {}
            found = first.get("criteria") if isinstance(first, dict) else None
            options = list(found) if q.kind == "choice" and isinstance(found, dict) else []
            self.option.clear()
            self.option.addItems(options)
            if q.option in options:
                self.option.setCurrentText(q.option)
            self.option.setVisible(bool(options))
            self.option_label.setVisible(bool(options))
        finally:
            self.filling = was

    def fill_items(self) -> None:
        was = self.filling
        self.filling = True
        try:
            fetch = self.draft.fetch
            found = fetch.items if fetch is not None else ()
            put(self.items, [("", i.published, i.dated_by, i.source, i.title) for i in found])
            for r, item in enumerate(found):
                tick = self.items.item(r, 0)
                if tick is None or fetch is None:
                    continue
                late = news.blocked(item, fetch.as_of)
                tick.setText(BLOCKED if late else "")
                flags = Qt.ItemFlag.ItemIsSelectable
                if not late:
                    flags |= Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                tick.setFlags(flags)
                tick.setCheckState(Qt.CheckState.Checked if item.kept else Qt.CheckState.Unchecked)
            for r, item in enumerate(found):
                title = self.items.item(r, 4)
                if title is not None:
                    title.setToolTip(item.title)
            self.items_note.setText(news.foot(fetch) if fetch is not None else NO_NEWS)
        finally:
            self.filling = was

    def chosen(self) -> list[str]:
        """The judges that a pay button asks: the ticked ones."""
        return [name for name, tick in self.asked_of.items() if tick.isChecked()]

    def refresh(self) -> None:
        """Read the case and its ledger again and say what there is to ask. Calls nothing."""
        draft = self.draft
        idle = not self.running
        if self.given is None:
            self.judges = drafts.judges(draft)
        self.place.setText(f"The case: {draft.path}" if draft.path is not None else NO_PLACE)
        for name, said in drafts.sent(draft, self.judges):
            if self.sent[name].toPlainText() != said:
                self.sent[name].setPlainText(said)
        q = drafts.question(draft)
        self.more.setText(f"This case has {q.others} more question(s). They are sent as they are; "
                          "the window edits the first." if q.others else "")
        self.more.setVisible(bool(q.others))
        keyless = []
        for name, tick in self.asked_of.items():
            missing = drafts.needs(self.judges[name])
            tick.setToolTip("" if missing is None else f"no key in the environment ({missing}): {name} cannot be asked")
            if missing is not None:
                keyless.append(f"{name} ({missing})")
            if missing is not None and tick.isChecked():
                tick.blockSignals(True)
                tick.setChecked(False)
                tick.blockSignals(False)
            tick.setEnabled(idle and missing is None)
        self.keys_note.setText(f"No key in the environment for {', '.join(keyless)}: not asked. "
                               "A row still reads what the ledger holds." if keyless else "")

        problem = ""
        everyone: list[Row] = []
        self.once, self.floors = [], []
        self.summary.setText(self.summed())
        match drafts.spec(draft):
            case Ok(spec):
                judges, names = list(self.judges.values()), list(self.judges)
                everyone = compare(judges, spec.case, spec.target, ledger=spec.ledger, budget=spec.budget,
                                   floors=True, repeats=spec.repeats, shuffles=spec.shuffles)
                ticked = set(self.chosen())
                self.floors = [row for name, row in zip(names, everyone, strict=True) if name in ticked]
                self.once = compare([self.judges[n] for n in names if n in ticked], spec.case, spec.target,
                                    ledger=spec.ledger, budget=spec.budget, floors=False, repeats=spec.repeats,
                                    shuffles=spec.shuffles)
            case Err(bad):
                problem = problem_text(bad)
        lines, notes = cells(everyone)
        put(self.table, lines)
        fit(self.table)
        self.judge_notes.setText("\n".join(notes))
        self.judge_notes.setVisible(bool(notes))

        can = idle and not problem and not self.trouble and draft.path is not None
        for pay, name, rows in ((self.once_button, "Ask once", self.once), (self.floors_button, "The floors",
                                                                             self.floors)):
            calls = sum(row.quote.calls for row in rows)
            if not self.chosen():
                pay.setText(f"{name} · no judge is ticked")
            elif problem or not calls:
                pay.setText(f"{name} · nothing left to ask")
            else:
                pay.setText(f"{name} · {drafts.pay_label(rows)}")
            pay.setEnabled(can and calls > 0)
        self.stop_button.setVisible(self.running and self.stoppable)

        provider = str(self.provider.currentData())
        model = self.provider.model()
        if isinstance(model, QStandardItemModel):
            for i in range(self.provider.count()):
                model.item(i).setEnabled(drafts.provider_needs(str(self.provider.itemData(i))) is None)
        if drafts.provider_needs(provider) is not None:  # move to the first provider that can be asked
            free = next((i for i in range(self.provider.count())
                         if drafts.provider_needs(str(self.provider.itemData(i))) is None), -1)
            if free >= 0:
                self.provider.blockSignals(True)
                self.provider.setCurrentIndex(free)
                self.provider.blockSignals(False)
                provider = str(self.provider.currentData())
        self.fetch_button.setText(f"Fetch · 1 request to {provider}")
        self.fetch_button.setEnabled(idle and draft.path is not None and drafts.provider_needs(provider) is None)

        for widget in self.editors:
            widget.setEnabled(idle)
        for widget in (self.question_id, self.kind, self.option, self.instructions, self.criteria):
            widget.setEnabled(idle and not self.locked)
        self.desk_button.setEnabled(idle and not problem and not self.trouble and draft.path is not None)
        self.desk_note.setText(self.desk_words(problem) if idle else "")

        if self.locked and not problem:
            problem = (f"The first question is of type `{q.kind}`, which the fields here cannot hold. "
                       "It is sent as it is.")
        words = [self.last, self.trouble, problem, "" if draft.path is not None else NO_PLACE, draft.said]
        self.note.setText(next((s for s in words if s), ASKS))

    def summed(self) -> str:
        """The case in one line, over the judges: its facts, its news, its question and what is read from the answer."""
        draft = self.draft
        fetch = draft.fetch
        if fetch is None:
            held = draft.raw.get("state", {}).get("news") if isinstance(draft.raw.get("state"), dict) else None
            told = f"{len(held)} news items, no fetch beside the case" if isinstance(held, list) and held else "no news"
        else:
            kept = sum(i.kept for i in fetch.items)
            told = f"{kept} of {len(fetch.items)} news items kept, as of {fetch.as_of}"
        q = drafts.question(draft)
        kind = next((shown for shown, own in KINDS.items() if own == q.kind), q.kind)
        match drafts.spec(draft):
            case Ok(spec):
                facts = len(spec.case.players)
                return (f"The case: {facts} facts · {told} · the question `{q.id}` ({kind}) · "
                        f"read from the answer: {named(spec.target)}")
        none = not draft.raw.get("facts") and not draft.raw.get("list_facts")
        return (f"The case: {'no facts' if none else 'facts with a problem'} · {told} · "
                f"the question `{q.id}` ({kind})")

    def desk_words(self, problem: str) -> str:
        """What the desk would have to ask for the judge chosen, in the desk's own sentence."""
        name = self.desk_judge.currentText()
        if problem or name not in self.judges:
            return ""
        match drafts.spec(self.draft, self.judges[name]):
            case Ok(spec):
                view = read(spec)
                return f"The desk on {name}, by the case's plan: {view.problem or view.bill}"
        return ""

    # --- the reader's steps: none of them asks ----------------------------------------------------------------

    def use(self, draft: Draft, *, write: bool = False) -> None:
        """Take `draft` as the case. With `write`, its files are written, when it has a place."""
        self.draft, self.trouble = draft, ""
        if write and draft.path is not None:
            match drafts.save(draft):
                case Err(reason):
                    self.last = reason
        self.show_draft()
        self.refresh()

    def take(self) -> None:
        """The click under the state: the text as the state, or as a whole case file."""
        if self.running:
            return
        match drafts.taken(self.draft, self.state_text.toPlainText()):
            case Ok(draft):
                self.last = ""
                self.use(draft)
            case Err(reason):
                self.last = reason
                self.refresh()

    def open_path(self, path: Path) -> None:
        if self.running:
            return
        match drafts.opened(Path(path)):
            case Ok(draft):
                self.last = ""
                self.use(draft)
            case Err(reason):
                self.last = reason
                self.refresh()

    def save_as(self, path: Path) -> None:
        """Give the case a place: its case file and fetch are written there and its ledger is copied."""
        if self.running:
            return
        self.typing.stop()
        self.apply()
        match drafts.moved(self.draft, Path(path)):
            case Ok(draft):
                self.last = ""
                self.use(draft)
            case Err(reason):
                self.last = reason
                self.refresh()

    def choose_open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open a state or a case file", "", "JSON (*.json)")
        if path:
            self.open_path(Path(path))

    def choose_save(self) -> None:
        start = str(self.draft.path) if self.draft.path is not None else "case.json"
        path, _ = QFileDialog.getSaveFileName(self, "Where the case file lies", start, "JSON (*.json)")
        if path:
            self.save_as(Path(path))

    def typed(self, *_: object) -> None:
        """A key in the question's fields: take them in once the typing rests."""
        if not self.filling and not self.running:
            self.typing.start()

    def apply(self) -> None:
        """The question's fields into the draft. A question that cannot be asked is said, and the draft stays."""
        if self.running or self.filling or self.locked:
            return
        kind = KINDS[self.kind.currentText()]
        option = self.option.currentText() if kind == "choice" else ""
        form = (self.question_id.text().strip(), kind, self.instructions.toPlainText(), self.criteria.toPlainText())
        q = drafts.question(self.draft)
        if (*form, option) == (q.id, q.kind, q.instructions, q.criteria, q.option):
            if self.trouble:
                self.trouble = ""
                self.refresh()
            return
        if form[3] != q.criteria or kind != q.kind:  # the options changed under the target: it reads the first one
            match drafts.criteria_of(kind, form[3]):
                case Ok(dict() as found) if option not in found:
                    option = ""
        match drafts.asked(self.draft, *form, option):
            case Ok(draft):
                self.draft, self.trouble, self.last = draft, "", ""
                self.fill_option(drafts.question(draft))
            case Err(reason):
                self.trouble = reason
        self.refresh()

    def tick_item(self, item: QTableWidgetItem) -> None:
        """A tick in the items: exactly the ticked ones are the state's news."""
        if self.filling or self.running or item.column() != 0 or self.draft.fetch is None:
            return
        numbers = [r + 1 for r in range(self.items.rowCount())
                   if (tick := self.items.item(r, 0)) is not None and tick.checkState() == Qt.CheckState.Checked]
        match drafts.ticked(self.draft, numbers):
            case Ok(draft):
                self.last = ""
                self.use(draft, write=True)
            case Err(reason):
                self.last = reason
                self.show_draft()
                self.refresh()

    def regard(self) -> None:
        """The as-of day was edited: the fetch on screen is held to it."""
        fetch = self.draft.fetch
        day = self.as_of.text().strip()
        if self.filling or self.running or fetch is None or day == fetch.as_of:
            return
        match drafts.regarded(self.draft, day):
            case Ok(draft):
                self.last = ""
                self.use(draft, write=True)
            case Err(reason):
                self.last = reason
                self.refresh()

    def choose_judge(self, *_: object) -> None:
        """The case's judge: the one the desk opens on, and the one the case file names."""
        if self.filling or self.running:
            return
        name = self.desk_judge.currentText()
        judge = self.draft.raw.get("judge")
        if name in VENDORS and not (isinstance(judge, dict) and judge.get("kind") == name):
            self.draft = replace(self.draft, raw={**self.draft.raw, "judge": {"kind": name}})
        self.refresh()

    # --- the three buttons that ask -----------------------------------------------------------------------------

    def job(self, work: Callable[[threading.Event], object], after: Callable[[object], None], going: str, *,
            stoppable: bool) -> None:
        """Run `work` on a thread of its own and hand what it returns to `after` on this one."""
        halt = self.halt = threading.Event()
        self.outcome, self.after, self.stoppable = None, after, stoppable

        def run() -> None:
            try:
                self.outcome = work(halt)
            except Exception as failed:  # the window must come back from a run, whatever happened in it
                self.outcome = failed

        self.running = True
        self.counter.setText(going)
        self.stop_button.setEnabled(True)
        self.refresh()
        self.worker = threading.Thread(target=run, name="movedby-play-run", daemon=True)
        self.worker.start()
        self.clock.start()

    def ask(self, *, floors: bool) -> None:
        """The click on a pay button: ask what its label names, of the ticked judges."""
        if self.running:
            return
        pay = self.floors_button if floors else self.once_button
        quoted = pay.text()
        self.typing.stop()
        self.last = ""
        self.apply()
        self.refresh()  # the ledger may have moved since the label was written
        if pay.text() != quoted:
            self.last = CHANGED
            self.refresh()
            return
        if not pay.isEnabled():
            return
        match drafts.save(self.draft):  # what is asked is what the case file says
            case Err(reason):
                self.last = reason
                self.refresh()
                return
        match drafts.spec(self.draft):
            case Ok(spec):
                pass
            case Err(bad):
                self.last = problem_text(bad)
                self.refresh()
                return
        judges = [self.judges[name] for name in self.chosen()]
        self.to_ask = sum(row.quote.calls for row in (self.floors if floors else self.once))
        match load(spec.ledger):
            case Ok(rows):
                self.before = len(rows)
            case Err(_):
                self.before = 0
        workers = self.workers

        def work(halt: threading.Event) -> object:
            return compare(judges, spec.case, spec.target, ledger=spec.ledger, budget=spec.budget, pay=True,
                           floors=floors, repeats=spec.repeats, shuffles=spec.shuffles, workers=workers,
                           stop=halt.is_set)

        self.job(work, self.asked, f"0 of {self.to_ask} asked", stoppable=True)

    def asked(self, outcome: object) -> None:
        """A paid run has ended: say how. The table is read from the ledger, as always."""
        written = self.landed()
        if isinstance(outcome, Exception):
            self.last = f"the run ended with an error: {type(outcome).__name__}: {outcome}"
        elif self.halt.is_set():
            calls = "1 call was" if written == 1 else f"{written} calls were"
            self.last = f"Stopped: {calls} asked and written to the ledger. The buttons quote what is left."
        elif isinstance(outcome, list):
            self.last = "; ".join(f"{row.judge}: {row.problem}" for row in outcome if row.problem)

    def landed(self) -> int:
        """The ledger rows written since the run began."""
        match drafts.spec(self.draft):
            case Ok(spec):
                match load(spec.ledger):
                    case Ok(rows):
                        return len(rows) - self.before
        return 0

    def fetch(self) -> None:
        """The click on Fetch: one request to the provider chosen, saved beside the case."""
        if self.running or self.draft.path is None:
            return
        provider = str(self.provider.currentData())
        query, start, end = self.query.text().strip(), self.start.text().strip(), self.end.text().strip()
        as_of = self.as_of.text().strip() or None
        self.last = ""
        try:
            count = int(self.count.text())
        except ValueError:
            count = 0
        if not query or count < 1:
            self.last = "A fetch needs a query and a count of at least 1."
        elif drafts.provider_needs(provider) is not None:
            self.last = f"{provider}: no key in the environment ({drafts.provider_needs(provider)})"
        else:
            match sources.request(provider, query, start, end, count):
                case Err(reason):
                    self.last = reason
        if self.last:
            self.refresh()
            return
        fetcher = self.fetcher

        def work(_: threading.Event) -> object:
            return fetcher(provider, query, start, end, count, as_of=as_of)

        self.job(work, self.fetched, f"Asking {provider} once…", stoppable=False)

    def fetched(self, outcome: object) -> None:
        """The provider has answered: its items into the case, the fetch saved beside it."""
        match outcome:
            case Ok(fetch):
                match drafts.fetched(self.draft, fetch):
                    case Ok(draft):
                        self.use(draft, write=True)
                    case Err(reason):
                        self.last = reason
            case Err(reason):
                self.last = str(reason)
            case Exception() as failed:
                self.last = f"the fetch ended with an error: {type(failed).__name__}: {failed}"

    def stop(self) -> None:
        """The click on Stop: no further call starts; the calls on their way are written."""
        self.halt.set()
        self.stop_button.setEnabled(False)
        self.counter.setText(self.counter.text() + "; stopping, the calls on their way are being written")

    def tick(self) -> None:
        """One look at a run under way: the rows that landed, the counter, and whether it has ended."""
        if not self.running:
            return
        if self.worker is None or not self.worker.is_alive():
            self.finish()
            return
        if self.stoppable:
            self.refresh()
            if not self.halt.is_set():
                self.counter.setText(f"{self.landed()} of {self.to_ask} asked")

    def finish(self) -> None:
        self.clock.stop()
        if self.worker is not None:
            self.worker.join()
        self.running = False
        self.counter.setText("")
        after, self.after = self.after, None
        if after is not None:
            after(self.outcome)
        self.refresh()

    def open_desk(self) -> Desk | None:
        """The case in the reading desk, for the judge chosen. Opening asks nothing; the desk's own button pays."""
        if self.running:
            return None
        self.typing.stop()
        self.last = ""
        self.apply()
        name = self.desk_judge.currentText()
        if self.draft.path is None or self.trouble or name not in self.judges:
            self.refresh()
            return None
        match drafts.save(self.draft):
            case Err(reason):
                self.last = reason
                self.refresh()
                return None
        match drafts.spec(self.draft, self.judges[name]):
            case Ok(spec):
                desk = Desk(spec, theme=self.theme, pay=True)
                desk_window.OPEN.append(desk)
                desk.show()
                return desk
            case Err(bad):
                self.last = problem_text(bad)
                self.refresh()
        return None

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        self.typing.stop()
        if self.running:  # closing is a Stop: wait for the calls on their way, and keep what came back
            self.halt.set()
            self.finish()
        if self in OPEN:
            OPEN.remove(self)
        super().closeEvent(event)


def loop(app: QApplication) -> int:
    """Stay until the window is closed. A test replaces this to return at once."""
    return app.exec()


def run(draft: Draft | None = None, theme: Theme = HOUSE) -> int:
    """Open the playground on `draft`, or on an empty case, and stay until it is closed."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.styleHints().setColorScheme(scheme(theme))
    window = Play(draft, theme)
    OPEN.append(window)
    window.show()
    return loop(app)
