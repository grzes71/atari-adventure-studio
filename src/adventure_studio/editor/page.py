"""What the pages of the branch "Gra" have in common."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from .document import Document


class Page(QWidget):
    """Changes go out as functions of the document, because the document may refuse them."""

    act = Signal(object)

    def __init__(self):
        super().__init__()
        self.document: Document | None = None

    def load(self, document: Document) -> None:
        self.document = document
        self.show_document()

    def show_document(self) -> None:
        raise NotImplementedError
