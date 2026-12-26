"""Дела владельца: запись, сроки, личные данные (26.12.2026)."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core import matters as m  # noqa: E402

TODAY = date(2026, 12, 26)


class Matters(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        m.create("dolg-2026", "Долг по расписке", today=TODAY, base=self.base)

    def add(self, *a, **k):
        return m.add("dolg-2026", *a, base=self.base, **k)

    def show(self):
        return m.render(m.load("dolg-2026", self.base), today=TODAY)

    def test_deadlines_sorted_and_marked(self):
        self.add("deadline", "подать иск", day="01.03.2027")
        self.add("deadline", "ответить на письмо", day="2026-12-20")
        self.add("deadline", "отправить претензию", day="28.12.2026")
        t = self.show()
        self.assertLess(t.index("ответить"), t.index("отправить"))
        self.assertLess(t.index("отправить"), t.index("подать"))
        self.assertIn("просрочено на 6 дн.", t)
        self.assertIn("⚠ осталось 2 дн.", t)
        self.assertIn("просрочено: 1", m.summary(m.load("dolg-2026", self.base), today=TODAY))

    def test_done_removes_warning(self):
        self.add("deadline", "ответить", day="20.12.2026")
        m.done("dolg-2026", 1, base=self.base)
        self.assertNotIn("просрочено", self.show())

    def test_personal_data_removed(self):
        i = self.add("event", "звонил с номера +998 90 123 45 67", source="паспорт AB1234567")
        self.assertNotIn("123 45 67", i["text"])
        self.assertNotIn("1234567", i["source"])

    def test_bad_input(self):
        for bad in ("../x", "Долг", "a", "a/b"):
            with self.subTest(bad), self.assertRaises(m.MatterError):
                m.create(bad, "x", base=self.base)
        for a, k in ((("deadline", "без даты"), {}), (("event", "x"), {"day": "31.02.2026"}),
                     (("event", " "), {}), (("event", "я" * 601), {})):
            with self.subTest(a[1][:10]), self.assertRaises(m.MatterError):
                self.add(*a, **k)
        with self.assertRaises(m.MatterError):
            m.create("dolg-2026", "второй раз", base=self.base)

    def test_closed_is_kept_and_locked(self):
        self.add("doc", "расписка, подлинник у владельца", day="10.01.2026")
        m.close("dolg-2026", today=TODAY, base=self.base)
        self.assertIn("расписка", self.show())
        with self.assertRaises(m.MatterError):
            self.add("event", "после закрытия")

    def test_not_in_git(self):
        self.assertIn("work/matters/", (ROOT / ".gitignore").read_text("utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
