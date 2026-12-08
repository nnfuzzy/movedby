"""The reading desk's window (PySide6): one case and its ledger, top to bottom. It reads, and it cannot ask.

    the head     the question, the judge, the served model, the day of the answers, and the
                 switch between the targets
    the bill     the quote in one sentence
    the floors   the same request again and the same facts in other orders, as dots, with
                 the line as a band (`movedby.desk.strip`)
    the figure   the library's own chart (`movedby.plot.bars`), as the library draws it
    the facts    the report's table
    the ledger   the plan's rows, newest last

Everything shown is `movedby.desk.model`'s, which is the report's. Colours and type are the
theme's; the accent is on the facts the reading names and on nothing else.

Opened as it is, the window has no button: a view is `explain(..., pay=False)`, and nothing
here can send a request. Opened with `pay=True` it is the live sitting. Then the bill is
also a button whose label is the quote (`movedby.report.pay_text`), and a click on it is the
only thing that starts a call. The click runs `explain(pay=True, stop=...)` on a thread of
its own, under the case's budget. While it runs the window looks at the ledger a few times a
second: the rows land in the table, the floors gather their dots, a counter says how many of
how many. Stop, or closing the window, ends the run as `stop` does: no further call starts,
the calls on their way are written, and the bill is quoted again for what is left. Calls
that failed are asked again only by a click on a button that quotes them. There is no field
for a key: keys are read from the environment, as everywhere in the library.
"""

import sys
import threading
from collections.abc import Sequence

from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from movedby.casefile import Spec
from movedby.desk.model import (
    FACT_COLUMNS,
    LEDGER_COLUMNS,
    View,
    facts,
    head,
    landed,
    ledger,
    ledger_row,
    named_facts,
    options,
    plan_keys,
    read,
    rows_of,
)
from movedby.desk.strip import forming, strip
from movedby.plot import WIDTH, bars
from movedby.report import pay_text, problem_text
from movedby.result import Err
from movedby.run import explain, scale_of
from movedby.target import Target, named
from movedby.theme import HOUSE, Theme, dark

MARGIN = 28
LEDGER_ROWS = 12  # rows of the ledger on screen; the rest scrolls
ROW = 30  # pixels a table row and its header are high, so a table can be as tall as its rows
NUMBERS = {"value", "leave-one-out", "halves", "repeat", "answer", "ms"}  # columns set to the right
TICK = 150  # milliseconds between two looks at the ledger while a run is going
READS = "This window reads and never asks: nothing here can call a judge or spend anything."
ASKS = ("Nothing is asked until the button is pressed. A click asks the calls its label names, under the "
        "case's budget. Keys are read from the environment.")
PAID = "Every answer is in the ledger: there is nothing to pay."
GOING = ("A run is going: the calls the bill names are being asked. Stop ends it, and what was asked by then "
         "stays in the ledger.")
PAGE = round(100 * WIDTH) + 2 * MARGIN  # a page is as wide as the library's figures, with or without one on it

OPEN: list["Desk"] = []  # the windows `run` opened, so they are not collected while they are on screen


def face(wanted: Sequence[str], last: str) -> str:
    """The first of `wanted` this machine has, as the charts choose theirs."""
    have = set(QFontDatabase.families())
    return next((name for name in wanted if name in have), last)


def scheme(theme: Theme) -> Qt.ColorScheme:
    """The drawing the platform is asked for, so what it draws itself (a tick's box, a scroll bar) fits the theme."""
    return Qt.ColorScheme.Dark if dark(theme) else Qt.ColorScheme.Light


def sheet(theme: Theme) -> str:
    """The window's style, from the theme's tokens and nothing else."""
    sans, serif = face(theme.font, "sans-serif"), face(theme.display, "serif")
    return f"""
        QWidget {{ background: {theme.paper}; color: {theme.ink}; font-family: "{sans}"; font-size: 13px; }}
        QLabel#title {{ font-family: "{serif}"; font-size: 24px; }}
        QLabel#section {{ font-family: "{serif}"; font-size: 17px; padding-top: 18px; }}
        QLabel#label, QLabel#note {{ color: {theme.ink_soft}; }}
        QLabel#by {{ color: {theme.ink_soft}; font-size: 12px; }}
        QLabel#bill {{ background: {theme.ground}; padding: 10px 12px; }}
        QPushButton {{ background: {theme.ink}; color: {theme.paper}; border: none; padding: 8px 16px;
                       font-size: 14px; }}
        QPushButton:disabled {{ background: {theme.quiet}; }}
        QPushButton#stop {{ background: {theme.paper}; color: {theme.ink}; border: 1px solid {theme.ink}; }}
        QTableWidget {{ gridline-color: {theme.grid}; border: 1px solid {theme.hairline};
                        selection-background-color: {theme.ground}; selection-color: {theme.ink}; }}
        QHeaderView::section {{ background: {theme.ground}; color: {theme.ink_soft}; border: none;
                                border-bottom: 1px solid {theme.hairline}; padding: 4px 8px; }}
        QComboBox {{ border: 1px solid {theme.hairline}; padding: 3px 10px; min-width: 190px; }}
        QScrollArea {{ border: none; }}
    """


def label(text: str, name: str = "") -> QLabel:
    out = QLabel(text)
    out.setObjectName(name)
    out.setWordWrap(True)
    out.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return out


def canvas(fig: Figure) -> QWidget:
    """A figure as a widget, at the size it was drawn for, so its caption stays where the library put it."""
    # imported here, after PySide6: matplotlib takes the Qt binding that is already loaded
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

    out = FigureCanvasQTAgg(fig)
    width, height = fig.get_size_inches() * fig.dpi
    out.setFixedSize(round(width), round(height))
    return out


def table(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> QTableWidget:
    out = QTableWidget(len(rows), len(columns))
    out.setHorizontalHeaderLabels(list(columns))
    out.verticalHeader().setVisible(False)
    out.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    out.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    out.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    out.setWordWrap(False)
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            item = QTableWidgetItem(text)
            if columns[c] in NUMBERS:
                item.setTextAlignment(right)
            out.setItem(r, c, item)
    header = out.horizontalHeader()
    header.setFixedHeight(ROW)
    out.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    out.verticalHeader().setDefaultSectionSize(ROW)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(len(columns) - 1, QHeaderView.ResizeMode.Stretch)
    return out


def extend(out: QTableWidget, columns: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """Rows added at the end of a table: a ledger only grows."""
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    first = out.rowCount()
    out.setRowCount(first + len(rows))
    for r, row in enumerate(rows, first):
        for c, text in enumerate(row):
            item = QTableWidgetItem(text)
            if columns[c] in NUMBERS:
                item.setTextAlignment(right)
            out.setItem(r, c, item)


def cell(out: QTableWidget, row: int, column: int) -> QTableWidgetItem:
    item = out.item(row, column)
    if item is None:  # `table` fills every cell
        raise LookupError(f"no cell at row {row}, column {column}")
    return item


def fit(out: QTableWidget, most: int | None = None) -> None:
    """As tall as its rows, or as `most` of them: the page scrolls, not a short table."""
    shown = out.rowCount() if most is None else min(out.rowCount(), most)
    out.setFixedHeight(ROW * (shown + 1) + 2 * out.frameWidth())
    if most is None:
        out.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


class Desk(QMainWindow):
    """The window. `view` is what it shows now; the other attributes are its parts, as the tests read them.

    With `pay=True` the bill is also a button, and `running` says whether a paid run is going.
    """

    def __init__(self, spec: Spec, targets: Sequence[Target] | None = None, theme: Theme = HOUSE, *,
                 pay: bool = False, workers: int = 8):
        super().__init__()
        self.spec, self.theme, self.pay, self.workers = spec, theme, pay, workers
        self.targets = options(spec, targets)
        self.running = False
        self.halt = threading.Event()  # set by Stop and by closing the window; the run's `stop` reads it
        self.worker: threading.Thread | None = None
        self.outcome: object = None  # what the run's `explain` returned
        self.last = ""  # how the last run ended, in words; empty when it ended with every answer
        self.offer: View | None = None  # the view whose quote the button shows
        self.retry = False  # whether that quote is for the calls that failed before
        self.keys: frozenset[str] = frozenset()
        self.before, self.to_ask, self.dots = 0, 0, (0, 0)
        self.clock = QTimer(self)
        self.clock.setInterval(TICK)
        self.clock.timeout.connect(self.tick)
        self.setWindowTitle(f"movedby · {spec.judge.name} · {spec.ledger.name}")
        self.setStyleSheet(sheet(theme))
        self.switch = QComboBox()
        self.switch.addItems([named(t) for t in self.targets])
        first = self.targets.index(spec.target) if spec.target in self.targets else 0
        self.switch.setCurrentIndex(first)
        self.switch.currentIndexChanged.connect(self.choose)
        self.area = QScrollArea()  # not `scroll`: that is a method of every widget
        self.area.setWidgetResizable(True)
        self.setCentralWidget(self.area)
        self.choose(first)
        self.resize(max(self.page.sizeHint().width(), PAGE) + 40, 940)

    def choose(self, index: int) -> None:
        """Read the case for the target at `index` and lay the page out again."""
        if self.running:  # the switch is locked while a run goes; this is for a caller that is not the switch
            return
        self.last = ""
        self.look(self.targets[index])

    def look(self, target: Target) -> None:
        """Read the ledger for `target`, find what there is to pay, and lay the page out."""
        self.view = read(self.spec, target)
        self.offer, self.retry = (self.view, False) if self.view.quote is not None else (None, False)
        if self.pay and self.view.quote is None and self.view.explanation is None:
            again = read(self.spec, target, retry_failed=True)  # nothing to read: are there failed calls to ask again?
            if again.quote is not None:
                self.offer, self.retry = again, True
        self.fill(self.view)

    def payable(self) -> bool:
        """Whether a click may start a run: the desk was opened to pay, and the budget allows the quote."""
        return self.pay and self.offer is not None and self.offer.quote is not None and self.offer.refusal is None

    def fill(self, view: View) -> None:
        self.switch.setParent(None)  # off the page that is about to be replaced: the switch outlives it
        page = QWidget()
        page.setMinimumWidth(PAGE)
        column = QVBoxLayout(page)
        column.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        column.setSpacing(8)

        # the title is the case's target, so who made the window is a line above it, apart from the judge's name
        self.by = label(" · ".join(part for part in ("The desk", self.theme.signature) if part), "by")
        self.by.setWordWrap(False)
        column.addWidget(self.by)
        top = QHBoxLayout()
        self.title = label(view.title, "title")
        top.addWidget(self.title, 1)
        top.addWidget(label("target", "label"), 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addLayout(top)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setColumnStretch(1, 1)
        self.head: dict[str, QLabel] = {}
        for row, (name, said) in enumerate(head(view)):
            what = label(name, "label")
            what.setWordWrap(False)
            grid.addWidget(what, row, 0)
            self.head[name] = label(said)
            grid.addWidget(self.head[name], row, 1)
        column.addLayout(grid)

        column.addWidget(label("The bill", "section"))
        offer = self.offer
        self.bill = label(view.bill or (offer.bill if offer is not None else ""), "bill")
        self.bill.setVisible(bool(self.bill.text()))
        column.addWidget(self.bill)
        self.pay_button: QPushButton | None = None
        self.stop_button: QPushButton | None = None
        self.counter = label("", "note")
        self.counter.setVisible(False)
        if self.pay:  # a window opened to read has no button at all
            row_of_buttons = QHBoxLayout()
            if self.payable() and offer is not None and offer.quote is not None:
                self.pay_button = QPushButton(pay_text(offer.quote))  # the label is the quote
                self.pay_button.setObjectName("pay")
                self.pay_button.clicked.connect(self.start)
                row_of_buttons.addWidget(self.pay_button)
            self.stop_button = QPushButton("Stop")
            self.stop_button.setObjectName("stop")
            self.stop_button.clicked.connect(self.stop)
            self.stop_button.setVisible(False)
            row_of_buttons.addWidget(self.stop_button)
            row_of_buttons.addWidget(self.counter)
            row_of_buttons.addStretch(1)
            column.addLayout(row_of_buttons)
        self.said = label(self.last, "note")  # how the last run ended
        self.said.setVisible(bool(self.last) and self.last != view.problem)
        column.addWidget(self.said)
        if view.problem:
            words = view.problem
        elif offer is not None and offer.refusal:
            words = offer.refusal
        elif not self.pay:
            words = READS
        else:
            words = ASKS if self.payable() else PAID
        self.note = label(words, "note")
        column.addWidget(self.note)

        self.strip: QWidget | None = None
        self.chart: QWidget | None = None
        self.floors_title = label("The floors", "section")
        self.floors_title.setVisible(view.explanation is not None)
        column.addWidget(self.floors_title)
        self.floors_box = QVBoxLayout()  # the strip's place: empty until there are floors, or dots of a run
        column.addLayout(self.floors_box)
        if view.explanation is not None:
            self.strip = canvas(strip(view.explanation, self.theme, scale_of(view.target)))
            self.floors_box.addWidget(self.strip)
            column.addWidget(label("The figure", "section"))
            self.chart = canvas(bars(view.explanation, view.spec.case, theme=self.theme))
            column.addWidget(self.chart)

        column.addWidget(label("The facts", "section"))
        self.facts = table(FACT_COLUMNS, facts(view))
        accent, ink, named_here = QColor(self.theme.accent), QColor(self.theme.ink), named_facts(view)
        for r in range(self.facts.rowCount()):  # the accent marks what the reading names, and nothing else
            colour = accent if cell(self.facts, r, 0).text() in named_here else ink
            for c in (0, 1):
                cell(self.facts, r, c).setForeground(colour)
        fit(self.facts)
        column.addWidget(self.facts)

        column.addWidget(label("The ledger", "section"))
        self.ledger_note = label(self.counted(len(view.rows), view.of), "note")
        column.addWidget(self.ledger_note)
        self.ledger = table(LEDGER_COLUMNS, ledger(view))
        fit(self.ledger, LEDGER_ROWS)
        self.ledger.scrollToBottom()
        column.addWidget(self.ledger)
        column.addStretch(1)

        self.page = page
        self.area.setWidget(page)  # the page before this one is deleted here

    def counted(self, mine: int, of: int) -> str:
        """The sentence over the ledger table: how many of the file's rows are this plan's."""
        return f"{mine} of the {of} rows in {self.spec.ledger.name} belong to this plan; the newest is last."

    # --- the live sitting --------------------------------------------------------------------

    def start(self) -> None:
        """The click on the bill: ask what the quote names, on a thread of its own."""
        offer = self.offer
        if self.running or not self.payable() or offer is None or offer.quote is None:
            return
        spec, target, retry = self.spec, self.view.target, self.retry
        halt = self.halt = threading.Event()
        self.outcome, self.last = None, ""
        self.keys = plan_keys(spec)
        self.before, self.to_ask, self.dots = self.ledger.rowCount(), offer.quote.calls, (0, 0)

        def work() -> None:
            try:
                self.outcome = explain(spec.judge, spec.case, target, spec.estimator, ledger=spec.ledger,
                                       line=spec.line, budget=spec.budget, pay=True, repeats=spec.repeats,
                                       shuffles=spec.shuffles, workers=self.workers, retry_failed=retry,
                                       monotone=spec.monotone, noise_sd=spec.noise_sd, stop=halt.is_set)
            except Exception as failed:  # the window must come back from a run, whatever happened in it
                self.outcome = failed

        self.running = True
        self.switch.setEnabled(False)
        self.said.setVisible(False)
        if self.pay_button is not None:
            self.pay_button.setVisible(False)
        if self.stop_button is not None:
            self.stop_button.setEnabled(True)
            self.stop_button.setVisible(True)
        self.counter.setText(f"0 of {self.to_ask} asked")
        self.counter.setVisible(True)
        self.note.setText(GOING)
        self.worker = threading.Thread(target=work, name="movedby-desk-run", daemon=True)
        self.worker.start()
        self.clock.start()

    def stop(self) -> None:
        """The click on Stop: no further call starts; the calls on their way are written."""
        self.halt.set()
        if self.stop_button is not None:
            self.stop_button.setEnabled(False)
        self.counter.setText(self.counter.text() + "; stopping, the calls on their way are being written")

    def tick(self) -> None:
        """One look at the ledger while a run is going: new rows, the counter, the dots of the floors."""
        if not self.running:
            return
        spec, target = self.spec, self.view.target
        rows, of = rows_of(spec, self.keys)
        fresh = rows[self.ledger.rowCount():]
        if fresh:
            extend(self.ledger, LEDGER_COLUMNS, [ledger_row(spec, target, r) for r in fresh])
            fit(self.ledger, LEDGER_ROWS)
            self.ledger.scrollToBottom()
            self.ledger_note.setText(self.counted(self.ledger.rowCount(), of))
        if not self.halt.is_set():
            self.counter.setText(f"{len(rows) - self.before} of {self.to_ask} asked")
        repeats, orders = landed(spec, target, rows)
        if (len(repeats), len(orders)) != self.dots:
            self.dots = (len(repeats), len(orders))
            self.floors_title.setVisible(True)
            self.place(canvas(forming(repeats, orders, named(target), self.theme, scale_of(target))))
        if self.worker is None or not self.worker.is_alive():
            self.finish()

    def place(self, fresh: QWidget) -> None:
        """Put a strip where the strip was."""
        if self.strip is not None:
            self.floors_box.removeWidget(self.strip)
            self.strip.setParent(None)
            self.strip.deleteLater()
        self.strip = fresh
        self.floors_box.addWidget(fresh)

    def finish(self) -> None:
        """The run has ended: say how, then read the ledger again. The reading is the library's, made once."""
        self.clock.stop()
        if self.worker is not None:
            self.worker.join()
        match self.outcome:
            case Err(problem):
                self.last = problem_text(problem)
            case Exception() as failed:
                self.last = f"the run ended with an error: {type(failed).__name__}: {failed}"
            case _:
                self.last = ""
        self.running = False
        self.switch.setEnabled(True)
        self.look(self.view.target)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        if self.running:  # closing is a Stop: wait for the calls on their way to be written
            self.halt.set()
            self.clock.stop()
            if self.worker is not None:
                self.worker.join()
            self.running = False
        if self in OPEN:
            OPEN.remove(self)
        super().closeEvent(event)


def loop(app: QApplication) -> int:
    """Stay until the window is closed. A test replaces this to return at once."""
    return app.exec()


def run(spec: Spec, targets: Sequence[Target] | None = None, theme: Theme = HOUSE, *, pay: bool = False) -> int:
    """Open the desk on `spec` and stay until it is closed. With `pay` the bill is also a button."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.styleHints().setColorScheme(scheme(theme))
    desk = Desk(spec, targets, theme, pay=pay)
    OPEN.append(desk)
    desk.show()
    return loop(app)
