"""Специальные скиллы (договоры, претензии, труд): оформление и ссылки (23.12.2026).

Каждая ссылка на норму в скилле должна существовать в базе: скилл с несуществующей статьёй уведёт агента
к выдуманному ответу. Без базы (свежий клон) проверяется только оформление.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.verifier.citations import (  # noqa: E402
    _APPL_ALIASES, CITE_LIKE_RE, CITE_RE, CODE_ALIASES, UZ_ONLY_CODES)

SKILLS = ["contract-review", "nda-review", "claim-letter", "legal-risk", "idea-check", "legal-brief",
          "meeting-prep", "sign-check", "counterparty-check", "dismissal-check", "hiring-check",
          "worker-status", "pay-hours", "leave-check", "work-rules", "staff-investigation", "foreign-worker",
          "contract-draft", "case-file"]
MIT_ONLY = {"contract-draft"}
COMMON = ROOT / "agents" / "legal" / "SKILLS_COMMON.md"
DB = ROOT / "knowledge" / "laws" / "laws.sqlite"


def text(name: str) -> str:
    return (ROOT / ".claude" / "skills" / name / "SKILL.md").read_text("utf-8")


class SkillFormat(unittest.TestCase):
    def test_frontmatter_and_source(self):
        for name in SKILLS:
            with self.subTest(name):
                t = text(name)
                m = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", t)
                self.assertTrue(m, "нет заголовка name/description")
                self.assertEqual(m.group(1), name)
                self.assertLessEqual(len(m.group(2)), 1024)
                self.assertNotIn(": ", m.group(2), "двоеточие с пробелом ломает YAML")
                self.assertIn("agents/legal/SKILLS_COMMON.md", t)
                self.assertIn("MIT License" if name in MIT_ONLY else "Apache License 2.0", t)

    def test_listed_in_router_and_sources(self):
        router = text("legal-answer")
        common = COMMON.read_text("utf-8")
        for name in SKILLS:
            with self.subTest(name):
                self.assertIn(f"`{name}`", router)
                self.assertIn(f"`{name}`", common)

    def test_license_kept(self):
        self.assertIn("Apache License", (ROOT / "docs" / "licenses" / "APACHE-2.0.txt").read_text("utf-8"))
        self.assertIn("AI Lawtech", (ROOT / "docs" / "licenses" / "MIT-ailawtech.txt").read_text("utf-8"))


class SkillCitations(unittest.TestCase):
    def test_every_citation_is_recognised(self):
        for name in SKILLS:
            t = text(name)
            known = {m.span() for m in CITE_RE.finditer(t)}
            bad = [m.group(0) for m in CITE_LIKE_RE.finditer(t) if m.span() not in known]
            self.assertEqual(bad, [], name)

    def test_no_uzbek_criminal_code_alias(self):
        # «ЖК» это узбекское сокращение Уголовного кодекса; в русском скилле так по ошибке пишут жилищный (ЖилК)
        for name in SKILLS:
            self.assertNotRegex(text(name), r"\[ЖК ст", name)

    def test_every_citation_exists(self):
        if not DB.exists():
            self.skipTest("нет базы законов")
        con = store.connect(DB)
        self.addCleanup(con.close)
        loaded = {r[0] for r in con.execute("SELECT DISTINCT code FROM fragments")}
        if not loaded:
            self.skipTest("база законов пуста")
        missing = []
        for name in SKILLS:
            for m in CITE_RE.finditer(text(name)):
                code = CODE_ALIASES[re.sub(r"\s+", "", m.group("code").lower())]
                if code not in loaded:
                    continue
                art = m.group("art")
                if m.group("appl"):
                    art = _APPL_ALIASES[m.group("appl").lower()] + art
                part = m.group("part") or m.group("part2")
                lang = "uz" if code in UZ_ONLY_CODES else "ru"
                if not store.get_part(con, code, art, int(part) if part else None, language=lang):
                    missing.append(f"{name}: {m.group(0)}")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
