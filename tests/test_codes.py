"""Справочник актов agents/legal/CODES.md и команда `src.cli codes` (26.12.2026)."""
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import codes  # noqa: E402
from src.core.verifier.citations import CODE_ALIASES  # noqa: E402

SKILL = ROOT / ".claude" / "skills" / "legal-answer" / "SKILL.md"


class Codes(unittest.TestCase):
    def test_every_act_of_base_is_listed(self):
        acts = yaml.safe_load((ROOT / "agents/legal/sources.yaml").read_text("utf-8"))["acts"]
        listed = {c for a in codes.load() for c in a.codes}
        self.assertEqual({a["code"] for a in acts} - listed, set(), "нет строки в agents/legal/CODES.md")
        self.assertEqual(listed - {a["code"] for a in acts}, set(), "в CODES.md код, которого нет в sources.yaml")

    def test_every_row_is_parsed(self):
        rows = [r for r in codes.TABLE.read_text("utf-8").splitlines() if r.startswith("- ")]
        self.assertEqual(len(rows), len(codes.load()))

    def test_shown_citation_belongs_to_listed_act(self):
        for act in codes.load():
            for abbr in re.findall(r"`\[([^\s\]]+) (?:ст|п|прил)\. ", act.text):
                with self.subTest(f"{act.topic}: {abbr}"):
                    self.assertIn(abbr.lower(), CODE_ALIASES)

    def test_everyday_words(self):
        for query, code in {"штрафстоянка": "STOYT", "эвакуировали машину": "STOYT", "перепланировку": "MKDR",
                            "ушла в декрет": "POSOB", "коллектор": "BPOT", "открыть аптеку": "LICP",
                            "вернуть телефон в магазин": "TORG2", "пенсия": "PENSP", "призыв": "VSLU",
                            "школа": "SHKOLA", "охранник": "OHR"}.items():
            with self.subTest(query):
                self.assertIn(code, [c for a in codes.find(query)[:2] for c in a.codes])

    def test_code_and_abbreviation(self):
        self.assertEqual(codes.find("POSOB")[0].codes[0], "POSOB")
        self.assertEqual(codes.find("ззжн")[0].codes[0], "ZHEN")
        self.assertEqual(codes.find("ывапролдж"), [])

    def test_skill_points_to_command_and_stays_short(self):
        skill = SKILL.read_text("utf-8")
        self.assertIn("src.cli codes", skill)
        self.assertIn("Прочитай целиком `agents/legal/CODES.md`", skill)  # без этого ответы вышли слабее (26.12.2026)
        self.assertLess(len(skill.encode("utf-8")), 40_000, "список актов держим в agents/legal/CODES.md")

    def test_table_does_not_contradict_skill(self):
        self.assertNotIn("Целиком не читай", codes.TABLE.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
