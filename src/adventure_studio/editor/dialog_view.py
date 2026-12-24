"""A dialog as a graph of what is said and answered, with a form for the selected node."""

from __future__ import annotations

from collections import deque
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QFormLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..logic import DIALOG_TEXT_LINES
from ..model import MAX_OPTIONS, Dialog, DialogOption, Project, walk_actions
from .actions import ActionList, dump
from .document import Document
from .layers import unique
from .widgets import Ask, Choice, ConditionList, NameField, NewName, TextField, follow

END, NEW_NODE = "(koniec rozmowy)", "Nowy węzeł…"
BLUE, GOLD, GRAY = QColor("#33658a"), QColor("#e0a800"), QColor("#777")


def layout(dialog: Dialog) -> dict[str, tuple[int, int]]:
    """A column and a row for each node: the column tells how many answers lead to it."""
    columns: dict[str, int] = {}
    if dialog.start in dialog.nodes:
        columns[dialog.start] = 0
    waiting = deque(columns)
    while waiting:
        name = waiting.popleft()
        for option in dialog.nodes[name].options:
            if option.next in dialog.nodes and option.next not in columns:
                columns[option.next] = columns[name] + 1
                waiting.append(option.next)
    last = max(columns.values(), default=-1) + 1  # nothing leads to the rest
    places, rows = {}, {}
    for name in [*columns, *(name for name in dialog.nodes if name not in columns)]:
        column = columns.get(name, last)
        places[name] = column, rows.get(column, 0)
        rows[column] = rows.get(column, 0) + 1
    return places


def nodes_with(dialog: Dialog, element: str) -> list[str]:
    """The nodes that are called so or hold the name or text."""
    def holds(option: DialogOption) -> bool:
        return element in (option.text, option.next) or any(
            element in str(one.value) for one in [*option.conditions, *walk_actions(option.actions)])

    return [name for name, node in dialog.nodes.items()
            if element in (name, node.text) or any(map(holds, node.options))]


class Graph(QWidget):
    """The picture. Dragging from an answer leads it to another node, or to a new one."""

    chosen = Signal(str, int)  # a node and an answer, or -1
    connected = Signal(str, int, str)  # a node, its answer and where it leads; empty: a new node

    WIDTH, HEADER, OPTION, GAP, MARGIN = 260, 24, 22, 40, 50

    def __init__(self):
        super().__init__()
        self.dialog: Dialog | None = None
        self.selected = ""
        self.boxes: dict[str, QRectF] = {}
        self.options: dict[tuple[str, int], QRectF] = {}
        self._pressed: tuple[str, int] | None = None
        self._from, self._mouse = QPointF(), None  # where the button went down and where a drag is now

    def show_dialog(self, dialog: Dialog, selected: str) -> None:
        self.dialog, self.selected = dialog, selected
        self.boxes, self.options = {}, {}
        metrics, bottoms = QFontMetricsF(self.font()), {}
        for name, (column, _row) in layout(dialog).items():
            node = dialog.nodes[name]
            text = metrics.boundingRect(QRectF(0, 0, self.WIDTH - 16, 1000), Qt.TextWordWrap, node.text).height()
            x = self.MARGIN + column * (self.WIDTH + 130)
            y = bottoms.get(column, self.MARGIN + 30 * (column % 2))
            top = y + self.HEADER + text + 12
            for number in range(len(node.options)):
                self.options[name, number] = QRectF(x + 6, top + number * self.OPTION, self.WIDTH - 12, self.OPTION - 3)
            box = self.boxes[name] = QRectF(x, y, self.WIDTH, top - y + len(node.options) * self.OPTION + 4)
            bottoms[column] = box.bottom() + self.GAP
        right = max((box.right() for box in self.boxes.values()), default=0)
        bottom = max((box.bottom() for box in self.boxes.values()), default=0)
        self.setMinimumSize(QSize(int(right) + 2 * self.MARGIN, int(bottom) + self.MARGIN))
        self.update()

    # --- drawing -------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#dfe4e8"))
        if not self.dialog:
            return
        for (name, number), place in self.options.items():
            self._draw_way(painter, place, self.dialog.nodes[name].options[number].next)
        for name in self.boxes:
            self._draw_node(painter, name)
        if self._pressed and self._pressed[1] >= 0 and self._mouse:
            painter.setPen(QPen(GOLD, 3))
            painter.drawLine(self._start(self.options[self._pressed]), self._mouse)

    @staticmethod
    def _start(place: QRectF) -> QPointF:
        return QPointF(place.right(), place.center().y())

    def _draw_way(self, painter: QPainter, place: QRectF, target: str | None) -> None:
        start = self._start(place)
        if target not in self.boxes:
            painter.setPen(GRAY if target is None else QColor("#c1121f"))
            painter.drawText(start + QPointF(14, 4), "koniec" if target is None else f"brak węzła {target}")
            return
        box, path = self.boxes[target], QPainterPath(start)
        if box.left() > start.x():
            end = QPointF(box.left(), box.top() + self.HEADER / 2)
            path.cubicTo(start + QPointF(60, 0), end - QPointF(60, 0), end)
            arrow = [end, end + QPointF(-9, -5), end + QPointF(-9, 5)]
        else:  # back: around, to the nearer edge
            side = 1 if start.y() > box.center().y() else -1
            end = QPointF(box.center().x(), box.bottom() if side > 0 else box.top())
            path.cubicTo(start + QPointF(90, side * 110), end + QPointF(0, side * 90), end)
            arrow = [end, end + QPointF(-5, side * 9), end + QPointF(5, side * 9)]
        painter.setPen(QPen(BLUE, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
        painter.setBrush(BLUE)
        painter.drawPolygon(QPolygonF(arrow))

    def _draw_node(self, painter: QPainter, name: str) -> None:
        node, box = self.dialog.nodes[name], self.boxes[name]
        chosen, metrics = name == self.selected, QFontMetricsF(self.font())
        painter.setPen(QPen(GOLD if chosen else GRAY, 3 if chosen else 1))
        painter.setBrush(Qt.white)
        painter.drawRect(box)
        header = QRectF(box.left() + 1, box.top() + 1, box.width() - 2, self.HEADER - 1)
        painter.fillRect(header, BLUE)
        painter.setPen(Qt.white)
        title = f"{name}  (początek)" if name == self.dialog.start else name
        painter.drawText(header.adjusted(6, 0, -6, 0), Qt.AlignVCenter, metrics.elidedText(title, Qt.ElideRight, box.width() - 16))
        painter.setPen(Qt.black)
        painter.drawText(QRectF(box.left() + 8, header.bottom() + 5, box.width() - 16, 1000), Qt.TextWordWrap, node.text)
        for number, option in enumerate(node.options):
            place = self.options[name, number]
            painter.setPen(QColor("#bbb"))
            painter.setBrush(QColor("#eef3f7"))
            painter.drawRect(place)
            painter.setPen(Qt.black)
            marks = ("◆ " if option.conditions else "", "  ⚙" if option.actions else "")
            room = place.width() - 12 - metrics.horizontalAdvance("".join(marks))
            text = marks[0] + metrics.elidedText(option.text, Qt.ElideRight, room) + marks[1]
            painter.drawText(place.adjusted(5, 0, -5, 0), Qt.AlignVCenter, text)

    # --- the mouse -----------------------------------------------------------

    def _at(self, point: QPointF) -> tuple[str, int] | None:
        for place, rect in self.options.items():
            if rect.contains(point):
                return place
        return next(((name, -1) for name, rect in self.boxes.items() if rect.contains(point)), None)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed, self._from, self._mouse = self._at(event.position()), event.position(), None
            if self._pressed:
                self.chosen.emit(*self._pressed)

    def mouseMoveEvent(self, event) -> None:
        far = (event.position() - self._from).manhattanLength() >= QApplication.startDragDistance()
        if self._pressed and (self._mouse or far):
            self._mouse = event.position()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        pressed, moved = self._pressed, self._mouse is not None
        self._pressed = self._mouse = None
        self.update()
        if not (pressed and moved and pressed[1] >= 0 and event.button() == Qt.LeftButton):
            return
        target = self._at(event.position())
        if target != pressed and pressed in self.options:
            self.connected.emit(*pressed, target[0] if target else "")


class DialogView(QWidget):
    act = Signal(object)  # a function of the document

    def __init__(self, ask: Ask):
        super().__init__()
        self.document: Document | None = None
        self.name, self.node = "", ""
        self._form_of: tuple | None = None
        self._options: list = []  # the answers shown, and the dialog and node they belong to
        self._options_of: tuple | None = None

        self.room = Choice()
        self.room.chosen.connect(lambda room: self._change("zmiana lokacji dialogu", lambda data: data.update(room=room)))
        self.add_node, self.delete_node = QPushButton("Dodaj węzeł"), QPushButton("Usuń węzeł")
        self.make_start = QPushButton("Ustaw jako początek")
        self.add_node.clicked.connect(lambda: self._new_node())
        self.delete_node.clicked.connect(self._delete_node)
        self.make_start.clicked.connect(
            lambda: self._change("zmiana początku rozmowy", lambda data: data.update(start=self.node)))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Lokacja"))
        for widget in (self.room, self.add_node, self.delete_node, self.make_start):
            bar.addWidget(widget)
        bar.addStretch()
        self.graph = Graph()
        self.graph.chosen.connect(self._clicked)
        self.graph.connected.connect(self._connect)
        self.area = QScrollArea(widgetResizable=True)
        self.area.setWidget(self.graph)
        hint = QLabel("Przeciągnij od odpowiedzi do węzła, żeby je połączyć, albo na puste miejsce, żeby dodać nowy węzeł. "
                      "◆ odpowiedź ma warunek, ⚙ coś robi.", wordWrap=True)

        self.form = QWidget()
        fields = QFormLayout(self.form)
        self.id, self.text = NameField(), TextField(lines=DIALOG_TEXT_LINES)
        self.id.renamed.connect(self._rename)
        self.text.edited.connect(lambda: self._change_node("zmiana wypowiedzi", {"text": self.text.value}, "text"))
        self.options = QListWidget()
        self.options.setFixedHeight(self.fontMetrics().lineSpacing() * MAX_OPTIONS + 14)
        self.options.currentRowChanged.connect(lambda _: self._option_chosen())
        self.add = QPushButton("Dodaj")
        self.up, self.down, self.delete = QPushButton("Wyżej"), QPushButton("Niżej"), QPushButton("Usuń")
        self.add.clicked.connect(self._add_option)
        self.up.clicked.connect(lambda: self._move_option(-1))
        self.down.clicked.connect(lambda: self._move_option(1))
        self.delete.clicked.connect(self._delete_option)
        buttons = QHBoxLayout()
        for button in (self.add, self.up, self.down, self.delete):
            buttons.addWidget(button)
        fields.addRow("Węzeł", self.id)
        fields.addRow("Wypowiedź", self.text)
        fields.addRow("Odpowiedzi", self.options)
        fields.addRow("", buttons)

        self.option_form = QWidget()
        fields = QFormLayout(self.option_form)
        fields.setContentsMargins(0, 0, 0, 0)
        self.option_text, self.conditions = TextField(single=True), ConditionList(ask)
        self.actions, self.next = ActionList(ask, rows=5), Choice()
        self.actions.tree.setMaximumHeight(self.fontMetrics().lineSpacing() * 7)
        self.option_text.edited.connect(
            lambda: self._change_option("zmiana odpowiedzi", {"text": self.option_text.value}, "option"))
        self.conditions.edited.connect(lambda: self._change_option(
            "zmiana warunków", {"if": [one.model_dump(mode="json", exclude_unset=True) for one in self.conditions.value]},
            "if", self.conditions.new))
        self.actions.edited.connect(lambda: self._change_option(
            "zmiana akcji", {"do": dump(self.actions.value)}, self.actions.merge, self.actions.new))
        self.actions.selected.connect(self._note_selection)
        self.next.chosen.connect(self._change_next)
        fields.addRow("Treść", self.option_text)
        fields.addRow("Widoczna, gdy", self.conditions)
        fields.addRow("Co się dzieje", self.actions)
        fields.addRow("Potem", self.next)
        side = QWidget()
        column = QVBoxLayout(side)
        column.addWidget(self.form)
        column.addWidget(self.option_form)
        column.addStretch()

        left = QVBoxLayout()
        left.addLayout(bar)
        left.addWidget(self.area, 1)
        left.addWidget(hint)
        page = QHBoxLayout(self)
        page.addLayout(left, 3)
        side_area = QScrollArea(widgetResizable=True, minimumWidth=430)
        side_area.setWidget(side)
        page.addWidget(side_area, 2)

    # --- what is shown -------------------------------------------------------

    @property
    def project(self) -> Project:
        return self.document.project

    @property
    def content(self) -> Dialog:
        return self.project.dialogs[self.name]

    @property
    def option(self) -> int | None:
        row = self.options.currentRow()
        return row if self.node and 0 <= row < len(self.content.nodes[self.node].options) else None

    def load(self, document: Document, name: str) -> None:
        if name != self.name:
            self.node = document.project.dialogs[name].start
        self.document, self.name = document, name
        self.show_document()

    def show_document(self) -> None:
        if self.node not in self.content.nodes:
            self.node = ""
        self.room.show_names(list(self.project.rooms), self.content.room)
        self.graph.show_dialog(self.content, self.node)
        self._show_node()

    def select(self, node: str, option: int | None = None) -> None:
        self._select(node, option)
        if self.node:
            box = self.graph.boxes[node].center().toPoint()
            self.area.ensureVisible(box.x(), box.y(), self.graph.WIDTH // 2, 100)

    def _select(self, node: str, option: int | None) -> None:
        self.node = node
        self.show_document()
        if self.node and option is not None:
            self.options.setCurrentRow(option)
        self._note_selection()

    def _show_node(self) -> None:
        self.form.setVisible(bool(self.node))
        ordinary = bool(self.node) and self.node != self.content.start
        self.delete_node.setEnabled(ordinary)
        self.make_start.setEnabled(ordinary)
        if self.node:
            node, key = self.content.nodes[self.node], (self.name, self.node)
            self.id.show_name(self.node)
            self.text.show_value(node.text, self.project)
            texts = [option.text for option in node.options]
            same = self._options_of == key
            row = follow(self._options, node.options, self.options.currentRow()) if same else 0
            self._options_of, self._options = key, node.options
            with QSignalBlocker(self.options):
                self.options.clear()
                self.options.addItems(texts)
                self.options.setCurrentRow(-1 if row is None or not texts else row)
            self.add.setEnabled(len(texts) < MAX_OPTIONS)
        self._show_option()

    def _show_option(self) -> None:
        number = self.option
        self.option_form.setVisible(number is not None)
        for button in (self.up, self.down, self.delete):
            button.setEnabled(number is not None)
        key = (self.name, self.node, number)
        same, self._form_of = key == self._form_of, key
        if number is None:
            return
        option, room = self.content.nodes[self.node].options[number], self.content.room
        self.option_text.show_value(option.text, self.project)
        self.conditions.show_value(option.conditions, self.project)
        self.actions.show_value(option.actions, self.project, room, False, same)
        names = [*self.content.nodes, END, NEW_NODE]
        self.next.show_names(names, END if option.next is None else option.next)

    def _clicked(self, node: str, option: int) -> None:
        self._select(node, option if option >= 0 else None)  # without scrolling under the mouse

    def _option_chosen(self) -> None:
        self._show_option()
        self._note_selection()

    def _note_selection(self) -> None:
        self.document.finish_selection("dialogs", self.name, self.node, self.option, self.actions.path)

    # --- changes -------------------------------------------------------------

    def _change(self, label: str, change: Callable[[dict], None], merge: str = "", new: NewName | None = None) -> None:
        """`change` gets the content of the file as it is written."""
        data = self.content.model_dump(mode="json", by_alias=True, exclude_unset=True)
        change(data)
        dialog, file = Dialog.model_validate(data), f"dialogs/{self.name}.json"

        def act(document: Document) -> None:
            added = document.with_new(*new) if new else {}
            document.change(label, {file: dialog, **added}, merge or None)

        self.act.emit(act)

    def _change_node(self, label: str, fields: dict, merge: str = "") -> None:
        node = self.node
        self._change(label, lambda data: data["nodes"][node].update(fields), merge and f"{self.name}-{node}-{merge}")

    def _change_option(self, label: str, fields: dict, merge: str = "", new: NewName | None = None) -> None:
        node, number = self.node, self.option
        if number is None:
            return

        def change(data: dict) -> None:
            option = data["nodes"][node]["options"][number]
            option.update(fields)
            for field in ("if", "do", "next"):  # left out of the file when there is nothing to say
                if field in fields and not fields[field]:
                    del option[field]

        self._change(label, change, merge and f"{self.name}-{node}-{number}-{merge}", new)

    def _set_options(self, label: str, change: Callable[[list], None], select: int) -> None:
        node = self.node
        self._change(label, lambda data: change(data["nodes"][node].setdefault("options", [])))
        self._form_of = None  # another answer may have the same number now
        with QSignalBlocker(self.options):
            self.options.setCurrentRow(min(select, self.options.count() - 1))
        self._show_option()
        self._note_selection()

    def _add_option(self) -> None:
        self._set_options("dodanie odpowiedzi", lambda options: options.append({"text": "Dalej."}), MAX_OPTIONS)

    def _delete_option(self) -> None:
        number = self.option
        self._set_options("usunięcie odpowiedzi", lambda options: options.pop(number), number)

    def _move_option(self, step: int) -> None:
        number = self.option
        if 0 <= number + step < self.options.count():
            self._set_options("zmiana kolejności odpowiedzi",
                              lambda options: options.insert(number + step, options.pop(number)), number + step)

    def _rename(self, new: str) -> None:
        old, dialog = self.node, self.name

        def rename(document: Document) -> None:
            document.rename_node(dialog, old, new)
            self.node = new  # the refresh that follows shows the same node

        self.act.emit(rename)

    def _change_next(self, target: str) -> None:
        if target == NEW_NODE:
            self._new_node(self.node, self.option)
        else:
            self._change_option("zmiana następnego węzła", {"next": None if target == END else target})

    def _connect(self, node: str, option: int, target: str) -> None:
        self.select(node, option)
        if target:
            self._change_option("połączenie węzłów", {"next": target})
        else:
            self._new_node(node, option)

    def _new_node(self, node: str = "", option: int | None = None) -> None:
        """Add a node, and lead an answer to it."""
        name = unique("wezel", self.content.nodes)

        def change(data: dict) -> None:
            data["nodes"][name] = {"text": "Nowa wypowiedź."}
            if option is not None:
                data["nodes"][node]["options"][option]["next"] = name

        self._change(f"dodanie węzła {name}", change)
        self.select(name)

    def _delete_node(self) -> None:
        name = self.node

        def change(data: dict) -> None:
            del data["nodes"][name]
            for node in data["nodes"].values():
                for option in node.get("options", []):
                    if option.get("next") == name:
                        del option["next"]

        self._change(f"usunięcie węzła {name}", change)
        self.select(self.content.start)
