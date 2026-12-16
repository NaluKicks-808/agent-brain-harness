"""The optional Claude Code guard hooks in adapters/claude-code/extras/hooks."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "adapters" / "claude-code" / "extras" / "hooks"


def run(hook, payload, home):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CLAUDE_CONFIG_DIR=str(home / ".claude"),
               PYTHONUTF8="1")
    return subprocess.run([sys.executable, str(HOOKS / hook)], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", env=env)


class ExtrasHooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def codex(self, command):
        return run("codex_model_floor.py", {"tool_name": "Bash", "tool_input": {"command": command}},
                   self.home).returncode

    def test_codex_floor_accepts_gpt6_point_releases(self):
        self.assertEqual(self.codex("codex exec --model gpt-6-sol x"), 0)
        self.assertEqual(self.codex("codex exec --model gpt-6.1-sol x"), 0)
        self.assertEqual(self.codex("ls"), 0)

    def test_codex_floor_without_a_model_follows_the_config_default(self):
        self.assertEqual(self.codex("codex exec x"), 2)
        (self.home / ".codex").mkdir()
        conf = self.home / ".codex" / "config.toml"
        conf.write_text('model = "gpt-6.1-sol"\n', encoding="utf-8")
        self.assertEqual(self.codex("codex exec x"), 0)
        conf.write_text("model = 'gpt-6-sol'\n", encoding="utf-8")
        self.assertEqual(self.codex("codex exec x"), 0, "single-quoted TOML")
        conf.write_text('[profiles.new]\nmodel = "gpt-6-sol"\n', encoding="utf-8")
        self.assertEqual(self.codex("codex exec x"), 2, "a profile's model is not the default")
        conf.write_text('model = "gpt-5.5"\n', encoding="utf-8")
        self.assertEqual(self.codex("codex exec x"), 2)

    def test_paused_lead_needs_the_tag_and_the_owners_words(self):
        (self.home / ".claude" / "harness").mkdir(parents=True)
        (self.home / ".claude" / "harness" / "paused_sessions.json").write_text(
            json.dumps({"s1": "Lead · Design"}), encoding="utf-8")
        transcript = self.home / "t.jsonl"

        def denied(prompt, to, message):
            rows = [{"type": "user", "message": {"content": prompt}},
                    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "unpause"}]}}]
            transcript.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            r = run("paused_lead_guard.py", {"tool_name": "SendMessage", "transcript_path": str(transcript),
                                             "tool_input": {"to": to, "message": message}}, self.home)
            self.assertEqual(r.returncode, 0, r.stderr)
            return '"deny"' in r.stdout

        self.assertTrue(denied("hello", "s1", "hi"))
        self.assertTrue(denied("hello", "s1", "[unpause] hi"), "the tag alone is not enough")
        self.assertTrue(denied("unpause design", "s1", "hi"), "the tag is still required")
        self.assertFalse(denied("unpause design", "s1", "[unpause] hi"))
        self.assertFalse(denied("wake the design lead", "s1", "[unpause] hi"))
        for no in ("Do not unpause Design", "don\u2019t wake the design lead", "never unpause it",
                   "How do I unpause Design?"):
            self.assertTrue(denied(no, "s1", "[unpause] hi"), no)
        self.assertFalse(denied("hello", "s2", "hi"))


if __name__ == "__main__":
    unittest.main()
