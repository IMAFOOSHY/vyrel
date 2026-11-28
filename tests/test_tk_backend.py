"""TkBackend logic, tested against a fake ``tkinter`` (no display needed).

The real Tk can't run in CI or over SSH, so these tests inject a tiny fake
``tkinter`` module that records every call.  They check what the backend asks
Tk to do, and how it behaves when the user closes the window.
"""

from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

from vyrel.gfx.tk_backend import TkBackend


class TclError(Exception):
    """Stands in for ``tkinter.TclError`` (the backend matches it by name)."""


class FakeCanvas:
    def __init__(self, root, **kw) -> None:
        self.root, self.kw, self.items, self.bg = root, kw, [], None

    def pack(self) -> None:
        pass

    def delete(self, tag) -> None:
        self.items.clear()

    def configure(self, **kw) -> None:
        self.bg = kw.get("bg", self.bg)

    def create_rectangle(self, *c, **kw): self.items.append(("rect", c, kw))
    def create_line(self, *c, **kw): self.items.append(("line", c, kw))
    def create_oval(self, *c, **kw): self.items.append(("oval", c, kw))
    def create_polygon(self, coords, **kw): self.items.append(("poly", tuple(coords), kw))
    def create_text(self, *c, **kw): self.items.append(("text", c, kw))


class FakeTk:
    instances: list = []

    def __init__(self) -> None:
        self.destroyed = False
        self.updates = 0
        self.afters: list = []
        self.title_text = None
        self.close_callback = None
        self.raised = 0
        FakeTk.instances.append(self)

    def title(self, text): self.title_text = text
    def protocol(self, name, callback): self.close_callback = callback
    def deiconify(self): pass
    def lift(self): self.raised += 1
    def update_idletasks(self): pass

    def update(self) -> None:
        if self.destroyed:
            raise TclError("application has been destroyed")
        self.updates += 1

    def after(self, ms, *rest): self.afters.append(ms)
    def destroy(self): self.destroyed = True


def fake_tkinter() -> types.ModuleType:
    mod = types.ModuleType("tkinter")
    mod.Tk = FakeTk
    mod.Canvas = FakeCanvas
    mod.TclError = TclError
    return mod


class TkBackendTestCase(unittest.TestCase):
    def setUp(self) -> None:
        FakeTk.instances = []
        patcher = mock.patch.dict(sys.modules, {"tkinter": fake_tkinter()})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tk = TkBackend()

    def open(self, w: int = 200, h: int = 100) -> FakeCanvas:
        self.tk.open("Title", w, h)
        return self.tk._canvas

    @property
    def root(self) -> FakeTk:
        return FakeTk.instances[-1]


class TestLifecycle(TkBackendTestCase):
    def test_open_creates_window_and_canvas(self) -> None:
        canvas = self.open(200, 100)
        self.assertEqual(self.root.title_text, "Title")
        self.assertEqual((canvas.kw["width"], canvas.kw["height"]), (200, 100))
        self.assertEqual((self.tk.width(), self.tk.height()), (200, 100))
        self.assertFalse(self.tk.closed())

    def test_closed_before_open(self) -> None:
        self.assertTrue(self.tk.closed())
        self.assertEqual((self.tk.width(), self.tk.height()), (0, 0))

    def test_open_twice_reuses_the_window(self) -> None:
        self.open()
        self.tk.open("Other", 5, 5)
        self.assertEqual(len(FakeTk.instances), 1)
        self.assertEqual(self.root.raised, 1)
        self.assertEqual(self.tk.width(), 200)

    def test_drawing_before_open_opens_a_default_window(self) -> None:
        self.tk.line(0, 0, 1, 1, 1, 2, 3)
        self.assertEqual((self.tk.width(), self.tk.height()), (640, 480))
        self.assertEqual(len(FakeTk.instances), 1)

    def test_present_and_poll_pump_events(self) -> None:
        self.open()
        before = self.root.updates
        self.tk.present()
        self.tk.poll()
        self.assertEqual(self.root.updates, before + 2)


class TestDrawing(TkBackendTestCase):
    def test_clear_sets_background_and_removes_items(self) -> None:
        canvas = self.open()
        self.tk.line(0, 0, 1, 1, 255, 255, 255)
        self.tk.clear(10, 20, 30)
        self.assertEqual(canvas.items, [])
        self.assertEqual(canvas.bg, "#0a141e")

    def test_pixel_is_a_one_pixel_rectangle(self) -> None:
        canvas = self.open()
        self.tk.pixel(3, 4, 255, 0, 0)
        kind, coords, kw = canvas.items[0]
        self.assertEqual((kind, coords), ("rect", (3, 4, 4, 5)))
        self.assertEqual((kw["fill"], kw["outline"]), ("#ff0000", "#ff0000"))

    def test_line(self) -> None:
        canvas = self.open()
        self.tk.line(1, 2, 3.5, 4, 0, 255, 0)
        self.assertEqual(canvas.items[0], ("line", (1, 2, 3.5, 4), {"fill": "#00ff00"}))

    def test_rect_filled_and_outline(self) -> None:
        canvas = self.open()
        self.tk.rect(10, 20, 30, 40, 1, 2, 3)
        self.tk.rect(10, 20, 30, 40, 1, 2, 3, fill=False)
        (_, c1, k1), (_, c2, k2) = canvas.items
        self.assertEqual(c1, (10, 20, 40, 60))
        self.assertEqual(c2, (10, 20, 40, 60))
        self.assertEqual(k1["fill"], "#010203")
        self.assertEqual(k2["fill"], "")
        self.assertEqual(k2["outline"], "#010203")

    def test_circle_uses_a_bounding_box(self) -> None:
        canvas = self.open()
        self.tk.circle(50, 60, 10, 255, 128, 0)
        self.tk.circle(50, 60, 10, 255, 128, 0, fill=False)
        (kind, coords, kw), (_, _, kw2) = canvas.items
        self.assertEqual((kind, coords), ("oval", (40, 50, 60, 70)))
        self.assertEqual(kw["fill"], "#ff8000")
        self.assertEqual(kw2["fill"], "")

    def test_polygon_is_flattened(self) -> None:
        canvas = self.open()
        self.tk.polygon([(0, 0), (10, 0), (5, 8)], 9, 9, 9)
        self.tk.polygon([(0, 0), (10, 0), (5, 8)], 9, 9, 9, fill=False)
        (kind, coords, kw), (_, _, kw2) = canvas.items
        self.assertEqual((kind, coords), ("poly", (0, 0, 10, 0, 5, 8)))
        self.assertEqual(kw["fill"], "#090909")
        self.assertEqual(kw2["fill"], "")

    def test_text_is_anchored_top_left(self) -> None:
        canvas = self.open()
        self.tk.text(5, 6, "hello", 255, 255, 255)
        kind, coords, kw = canvas.items[0]
        self.assertEqual((kind, coords), ("text", (5, 6)))
        self.assertEqual((kw["text"], kw["anchor"], kw["fill"]),
                         ("hello", "nw", "#ffffff"))

    def test_color_values_are_clamped(self) -> None:
        self.assertEqual(TkBackend._color(-5, 300, 127), "#00ff7f")


class TestClosing(TkBackendTestCase):
    def test_close_button_closes_for_real(self) -> None:
        self.open()
        self.root.close_callback()          # the user clicks the window's X
        self.assertTrue(self.tk.closed())
        self.assertTrue(self.root.destroyed)

    def test_drawing_after_close_is_ignored_and_never_reopens(self) -> None:
        self.open()
        self.root.close_callback()
        self.tk.clear(0, 0, 0)
        self.tk.line(0, 0, 1, 1, 1, 1, 1)
        self.tk.circle(1, 1, 1, 1, 1, 1)
        self.tk.polygon([(0, 0), (1, 1), (2, 0)], 1, 1, 1)
        self.tk.text(0, 0, "x", 1, 1, 1)
        self.tk.pixel(0, 0, 1, 1, 1)
        self.tk.rect(0, 0, 1, 1, 1, 1, 1)
        self.tk.present()
        self.tk.poll()
        self.tk.delay(100)
        self.tk.open("again", 10, 10)
        self.assertEqual(len(FakeTk.instances), 1, "a second window was opened")
        self.assertTrue(self.tk.closed())

    def test_explicit_close_is_idempotent(self) -> None:
        self.open()
        self.tk.close()
        self.tk.close()
        self.assertTrue(self.tk.closed())

    def test_window_destroyed_while_updating_is_handled(self) -> None:
        self.open()
        self.root.destroyed = True          # `update()` will now raise TclError
        self.tk.present()                   # must not propagate the error
        self.assertTrue(self.tk.closed())

    def test_while_not_closed_loop_ends_when_user_closes(self) -> None:
        self.open()
        frames = 0
        while not self.tk.closed():
            frames += 1
            self.tk.clear(0, 0, 0)
            self.tk.present()
            if frames == 3:
                self.root.close_callback()
        self.assertEqual(frames, 3)


class TestDelay(TkBackendTestCase):
    def test_delay_waits_in_small_slices_and_keeps_pumping(self) -> None:
        self.open()
        before = self.root.updates
        self.tk.delay(50)
        self.assertEqual(sum(self.root.afters), 50)
        self.assertTrue(all(0 < a <= 16 for a in self.root.afters))
        self.assertGreater(self.root.updates, before + 2)

    def test_zero_and_negative_delay_do_nothing(self) -> None:
        self.open()
        self.tk.delay(0)
        self.tk.delay(-20)
        self.assertEqual(self.root.afters, [])


if __name__ == "__main__":
    unittest.main()
