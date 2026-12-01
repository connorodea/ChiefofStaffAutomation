import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from chiefofstaff import engine
from chiefofstaff.cli import main
from chiefofstaff.skills import find_skill, load_roles, load_skills


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(list(argv))
    return code, buf.getvalue()


class CatalogTests(unittest.TestCase):
    def test_six_roles_thirty_skills(self):
        roles = load_roles()
        skills = load_skills()
        self.assertEqual(len(roles), 6)
        self.assertEqual(len(skills), 30)
        for r in roles:
            self.assertEqual(sum(s.role == r.slug for s in skills), 5, r.slug)

    def test_skill_names_unique_and_complete(self):
        skills = load_skills()
        self.assertEqual(len({s.name for s in skills}), 30)
        for s in skills:
            self.assertTrue(s.title and s.description and s.input_hint and s.instructions, s.ref)

    def test_find_skill_by_name_and_ref(self):
        self.assertEqual(find_skill("decision-memo").ref, "chief-of-staff/decision-memo")
        self.assertEqual(find_skill("inbox/reply-draft").name, "reply-draft")
        with self.assertRaises(KeyError):
            find_skill("nope")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = mock.patch.dict(os.environ, {"COS_HOME": str(self.home)})
        self.env.start()
        self.cwd = os.getcwd()
        os.chdir(self.home)

    def tearDown(self):
        os.chdir(self.cwd)
        self.env.stop()
        self.tmp.cleanup()

    def test_init_then_refuses_overwrite(self):
        self.assertEqual(run("init")[0], 0)
        self.assertTrue((self.home / "context.md").is_file())
        self.assertEqual(run("init")[0], 1)

    def test_monday_dry_run_includes_context_input_and_rules(self):
        run("init", "--example")
        inp = self.home / "cal.txt"
        inp.write_text("Mon 9:30 sync")
        code, out = run("monday", "--dry-run", "-i", str(inp))
        self.assertEqual(code, 0)
        self.assertIn("Monday weekly briefing", out)
        self.assertIn("Northlane Analytics", out)
        self.assertIn("Mon 9:30 sync", out)
        self.assertIn("Never invent numbers", out)
        self.assertIn("sends every message personally", out)

    def test_missing_context_is_a_clear_error(self):
        self.assertEqual(run("run", "agenda", "--dry-run")[0], 2)

    def test_example_command_copies_inputs(self):
        dest = self.home / "ex"
        self.assertEqual(run("example", str(dest))[0], 0)
        self.assertTrue((dest / "inputs" / "pipeline.csv").is_file())

    def test_claude_env_strips_api_billing_vars(self):
        captured = {}

        def fake_run(cmd, **kw):
            captured["env"] = kw["env"]
            captured["cmd"] = cmd
            return mock.Mock(returncode=0, stdout="ok", stderr="")

        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": "y"}), \
             mock.patch.object(engine.shutil, "which", return_value="/bin/claude"), \
             mock.patch.object(engine.subprocess, "run", side_effect=fake_run):
            self.assertEqual(engine.run_claude("hi"), "ok\n")
        self.assertNotIn("ANTHROPIC_API_KEY", captured["env"])
        self.assertNotIn("ANTHROPIC_BASE_URL", captured["env"])
        self.assertEqual(captured["cmd"][:2], ["/bin/claude", "-p"])

    def test_run_saves_output_and_history_feeds_monday(self):
        run("init", "--example")
        with mock.patch("chiefofstaff.cli.run_claude", return_value="Cedar: decide discount\n"):
            self.assertEqual(run("run", "commitment-tracker")[0], 0)
        saved = list((self.home / "outputs").glob("*/*.md"))
        self.assertEqual(len(saved), 1)
        _, out = run("monday", "--dry-run")
        self.assertIn("RECENT OUTPUTS", out)
        self.assertIn("Cedar: decide discount", out)


if __name__ == "__main__":
    unittest.main()
