"""The effect recorder ignores Revit housekeeping elements (live check, issue #167)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import apply_guard  # noqa: E402


class Id(object):
    def __init__(self, value):
        self.Value = value


class Event(object):
    def __init__(self, document, modified):
        self.document, self.modified = document, modified
        self.Operation = "TransactionCommitted"

    def GetDocument(self):
        return self.document

    def GetAddedElementIds(self):
        return []

    def GetModifiedElementIds(self):
        return [Id(v) for v in self.modified]

    def GetDeletedElementIds(self):
        return []


def test_housekeeping_elements_are_not_reported_as_modified():
    def plain(name, cls="Element"):
        return NS(Category=None, Name=name, GetType=lambda: NS(Name=cls))

    elements = {
        1: NS(Category=NS(), Name="Toposolid 1", GetType=lambda: NS(Name="Toposolid")),
        2: plain("System Data"),
        3: plain("AutoJoin Tracker Element"),
        4: plain("Some Other Element"),
        5: plain(""),
        6: plain("", "Level"),
    }
    document = NS(GetElement=lambda item: elements.get(item.Value))
    document.Equals = lambda other: other is document
    recorder = apply_guard.EffectRecorder(document)
    recorder.on_changed(None, Event(document, [1, 2, 3, 4, 5, 6]))
    assert recorder.committed()["modified"] == {"1", "4", "6"}
