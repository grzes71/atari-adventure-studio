"""How much memory the game takes, and the finished .xex; the work is done in another process."""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from ..builder import DoesNotFit, MemoryReport, build, measure
from ..model import Project, reference_problems
from ..writer import save_file
from .page import Page


class Built(NamedTuple):
    report: MemoryReport | None
    problem: str = ""
    exported: Path | None = None


def count_memory(project: Project) -> Built:
    """Of the game as it is in the editor, saved or not."""
    if problems := reference_problems(project):  # a missing file would show up as something else
        return Built(None, str(problems[0]))
    try:
        return Built(measure(project))
    except DoesNotFit as error:
        return Built(error.report, error.message)
    except Exception as error:  # there is nobody to raise it to
        return Built(None, str(error))


def export_game(root: Path, target: Path) -> Built:
    try:
        result = build(root)
        save_file(target, result.xex.read_bytes())
        return Built(result.report, exported=target)
    except DoesNotFit as error:
        return Built(error.report, error.message)
    except Exception as error:
        return Built(None, str(error))


class MemoryPage(Page):
    counted = Signal()  # asks for a new report

    def __init__(self):
        super().__init__()
        self._built: Built | None = None
        self._project: Project | None = None  # the version of the game that the report is about
        self.count = QPushButton("Policz")
        self.count.clicked.connect(self.counted)
        self.summary = QLabel(wordWrap=True)
        self.table = QTreeWidget(columnCount=2)
        self.table.setHeaderLabels(["Część gry", "Bajty"])
        self.table.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.header().setStretchLastSection(False)
        top = QHBoxLayout()
        top.addWidget(self.count)
        top.addWidget(self.summary, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)
        layout.addWidget(QLabel("Grafika i reguły są spakowane. Większa gra używa też pamięci pod ROM-em systemu.",
                                wordWrap=True))

    def show_busy(self) -> None:
        self.count.setEnabled(False)
        self.summary.setText("Liczę…")

    def show_built(self, built: Built, project: Project) -> None:
        self.count.setEnabled(True)
        self._built, self._project = built, project
        self._fill(built.report)
        self.show_document()

    def show_document(self) -> None:
        if not self.count.isEnabled():
            return
        if self._built is None:
            self.summary.setText("Naciśnij „Policz”. Pierwszy raz może to potrwać kilkanaście sekund.")
            return
        report, text = self._built.report, self._built.problem
        if report:
            size = sum(report.rooms.values()) + sum(report.charsets.values()) + report.title + report.music if text else 0
            missing = size - report.data_free
            if not text:
                text = (f"Wolne: {report.data_free} B, w tym pod ROM-em {report.data_free - report.free['main']} B. "
                        f"Zajęte: {report.data_used} B.")
            elif missing > 0:
                text = f"Brakuje {missing} B. Lokacje, zestawy znaków i ekran tytułowy z muzyką zajmują {size} B, a mieści się {report.data_free} B."
        else:
            text = f"Nie da się policzyć: {text}"
        if self.document and self.document.project != self._project:
            text += " Wynik jest nieaktualny: gra się zmieniła."
        self.summary.setText(text)

    def _fill(self, report: MemoryReport | None) -> None:
        self.table.clear()
        if report is None:
            return
        groups = {"Lokacje": report.rooms, "Zestawy znaków": report.charsets, "Dźwięki": report.sounds}
        for title, sizes in groups.items():
            top = QTreeWidgetItem(self.table, [title, str(sum(sizes.values()))])
            for name, size in sorted(sizes.items(), key=lambda one: (-one[1], one[0])):
                QTreeWidgetItem(top, [name, str(size)])
        if report.title:
            QTreeWidgetItem(self.table, ["Ekran tytułowy", str(report.title)])
        if report.music:
            QTreeWidgetItem(self.table, ["Muzyka z odtwarzaczem", str(report.music)])
        QTreeWidgetItem(self.table, ["Dane wspólne", str(report.shared)])
        if report.engine:
            QTreeWidgetItem(self.table, ["Silnik", str(report.engine)])
        self.table.expandAll()
