"""The reading desk's window (PySide6): one case and its ledger, top to bottom. It reads, and it cannot ask.

    the head     the question, the judge, the served model, the day of the answers, and the
                 switch between the targets
    the bill     the quote in one sentence
    the floors   the same request again and the same facts in other orders, as dots, with
                 the line as a band (`movedby.desk.strip`)
    the figure   the library's own chart (`movedby.plot.bars`), as the library draws it
    the facts    the report's table
    the ledger   the plan's rows, newest last

Everything shown is `movedby.desk.model`'s, which is the report's. The window has no button:
a view is `explain(..., pay=False)`, and nothing here can send a request. Colours and type
are the theme's; the accent is on the facts the reading names and on nothing else.
"""

import sys
from collections.abc import Sequence

from matplotlib.figure import Figure
from PySide6.QtCore import Qt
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
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from movedby.casefile import Spec
from movedby.desk.model import FACT_COLUMNS, LEDGER_COLUMNS, View, facts, head, ledger, named_facts, options, read
from movedby.desk.strip import strip
from movedby.plot import bars
from movedby.run import scale_of
from movedby.target import Target, named
from movedby.theme import HOUSE, Theme

MARGIN = 28
LEDGER_ROWS = 12  # rows of the ledger on screen; the rest scrolls
ROW = 30  # pixels a table row and its header are high, so a table can be as tall as its rows
NUMBERS = {"value", "leave-one-out", "halves", "repeat", "answer", "ms"}  # columns set to the right
READS = "This window reads and never asks: nothing here can call a judge or spend anything."

OPEN: list["Desk"] = []  # the windows `run` opened, so they are not collected while they are on screen


def face(wanted: Sequence[str], last: str) -> str:
    """The first of `wanted` this machine has, as the charts choose theirs."""
    have = set(QFontDatabase.families())
    return next((name for name in wanted if name in have), last)


def sheet(theme: Theme) -> str:
    """The window's style, from the theme's tokens and nothing else."""
    sans, serif = face(theme.font, "sans-serif"), face(theme.display, "serif")
    return f"""
        QWidget {{ background: {theme.paper}; color: {theme.ink}; font-family: "{sans}"; font-size: 13px; }}
        QLabel#title {{ font-family: "{serif}"; font-size: 24px; }}
        QLabel#section {{ font-family: "{serif}"; font-size: 17px; padding-top: 18px; }}
        QLabel#label, QLabel#note {{ color: {theme.ink_soft}; }}
        QLabel#bill {{ background: {theme.ground}; padding: 10px 12px; }}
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
    """The window. `view` is what it shows now; the other attributes are its parts, as the tests read them."""

    def __init__(self, spec: Spec, targets: Sequence[Target] | None = None, theme: Theme = HOUSE):
        super().__init__()
        self.spec, self.theme = spec, theme
        self.targets = options(spec, targets)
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
        self.resize(self.page.sizeHint().width() + 40, 940)

    def choose(self, index: int) -> None:
        """Read the case for the target at `index` and lay the page out again."""
        self.view = read(self.spec, self.targets[index])
        self.fill(self.view)

    def fill(self, view: View) -> None:
        self.switch.setParent(None)  # off the page that is about to be replaced: the switch outlives it
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        column.setSpacing(8)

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
        self.bill = label(view.bill, "bill")
        self.bill.setVisible(bool(view.bill))
        column.addWidget(self.bill)
        self.note = label(view.problem or READS, "note")
        column.addWidget(self.note)

        self.strip: QWidget | None = None
        self.chart: QWidget | None = None
        if view.explanation is not None:
            column.addWidget(label("The floors", "section"))
            self.strip = canvas(strip(view.explanation, self.theme, scale_of(view.target)))
            column.addWidget(self.strip)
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
        column.addWidget(label(f"{len(view.rows)} of the {view.of} rows in {view.spec.ledger.name} belong to "
                               "this plan; the newest is last.", "note"))
        self.ledger = table(LEDGER_COLUMNS, ledger(view))
        fit(self.ledger, LEDGER_ROWS)
        self.ledger.scrollToBottom()
        column.addWidget(self.ledger)
        column.addStretch(1)

        self.page = page
        self.area.setWidget(page)  # the page before this one is deleted here

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        if self in OPEN:
            OPEN.remove(self)
        super().closeEvent(event)


def loop(app: QApplication) -> int:
    """Stay until the window is closed. A test replaces this to return at once."""
    return app.exec()


def run(spec: Spec, targets: Sequence[Target] | None = None, theme: Theme = HOUSE) -> int:
    """Open the desk on `spec` and stay until it is closed."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    desk = Desk(spec, targets, theme)
    OPEN.append(desk)
    desk.show()
    return loop(app)
