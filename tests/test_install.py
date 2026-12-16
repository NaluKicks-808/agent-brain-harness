import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = str(ROOT / "install.py")


def snapshot(home):
    out = {}
    for d, _dirs, files in os.walk(str(home)):
        for f in files:
            p = Path(d) / f
            out[str(p.relative_to(home))] = p.read_bytes()
    return out


# Lean tools must never turn these off: agents work, look at pictures, and start and steer helpers with them.
TEAM_TOOLS = ("Bash", "ToolSearch", "Task", "Agent", "SendMessage", "TaskStop", "Read", "Monitor", "WebSearch")


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), SHELL="/bin/zsh",
                        PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1")
        self.bin = self.home / "bin"
        self.brain = self.home / "brain"

    def tearDown(self):
        self.tmp.cleanup()

    def run_install(self, *args):
        base = [sys.executable, INSTALL, "--yes", "--dir", str(self.brain), "--bin", str(self.bin), "--no-path"]
        r = subprocess.run(base + list(args), capture_output=True, text=True, encoding="utf-8", env=self.env,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def run_uninstall(self, *args, code=0):
        r = subprocess.run([sys.executable, INSTALL, "--uninstall", "--yes"] + list(args), capture_output=True,
                           text=True, encoding="utf-8", env=self.env, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout

    def test_install_rerun_dryrun_uninstall(self):
        before = snapshot(self.home)
        out = self.run_install("--dry-run", "--claude-hook")
        self.assertIn("would", out)
        self.assertEqual(snapshot(self.home), before, "dry run changed files")

        out = self.run_install("--claude-hook")
        self.assertIn("You're set. Next 3 things:", out)
        app = self.home / ".agent-brain-harness"
        self.assertTrue((app / "app" / "harness.py").is_file())
        self.assertTrue((app / "manifest.json").is_file())
        self.assertTrue((self.brain / ".harness" / "harness.json").is_file())
        self.assertTrue((self.bin / ("agent-brain-harness" + (".cmd" if os.name == "nt" else ""))).is_file())
        settings = json.loads((self.brain / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIn("role_card_hook.py", json.dumps(settings))
        installed = snapshot(self.home)

        out = self.run_install("--claude-hook")
        self.assertIn("Nothing to do", out)
        self.assertEqual(snapshot(self.home), installed, "rerun changed files")

        out = self.run_install("--dry-run", "--claude-hook")
        self.assertEqual(snapshot(self.home), installed, "dry run on installed home changed files")

        out = self.run_uninstall("--dry-run")
        self.assertEqual(snapshot(self.home), installed, "uninstall dry run changed files")

        self.run_uninstall()
        self.assertFalse((app / "manifest.json").exists())
        self.assertFalse((app / "app").exists())
        self.assertFalse(list(self.bin.glob("*")) if self.bin.exists() else False)
        self.assertTrue((self.brain / "wiki").is_dir(), "the brain must be kept")
        self.assertFalse((self.brain / ".claude" / "settings.json").exists())
        self.assertIn("Nothing to uninstall", self.run_uninstall())

    def test_settings_merge_keeps_other_keys_and_backs_up(self):
        (self.brain / ".claude").mkdir(parents=True)
        mine = {"model": "x", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}],
                                         "Stop": [{"hooks": [{"type": "command", "command": "echo bye"}]}]}}
        sp = self.brain / ".claude" / "settings.json"
        sp.write_text(json.dumps(mine), encoding="utf-8")
        self.run_install("--claude-hook")
        merged = json.loads(sp.read_text(encoding="utf-8"))
        self.assertEqual(merged["model"], "x")
        self.assertEqual(merged["hooks"]["Stop"], mine["hooks"]["Stop"])
        self.assertEqual(len(merged["hooks"]["SessionStart"]), 2)
        baks = list((self.brain / ".claude").glob("settings.json.bak-*"))
        self.assertEqual(len(baks), 1)
        self.assertEqual(json.loads(baks[0].read_text(encoding="utf-8")), mine)
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), mine)

    def test_lean_tools_are_opt_in_and_uninstall_removes_only_ours(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install()
        self.assertFalse(sp.exists(), "lean tools and hook must be off unless asked for")
        sp.parent.mkdir(parents=True, exist_ok=True)
        mine = {"permissions": {"deny": ["WebFetch", "Read(**/.env)"], "allow": ["Bash(ls:*)"]}}
        sp.write_text(json.dumps(mine), encoding="utf-8")
        self.run_install("--dry-run", "--claude-lean")
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), mine, "dry run changed settings")
        self.run_install("--claude-lean")
        perms = json.loads(sp.read_text(encoding="utf-8"))["permissions"]
        self.assertIn("Edit", perms["deny"])
        for tool in TEAM_TOOLS:
            self.assertNotIn(tool, perms["deny"], "a team needs this tool")
        self.assertEqual(perms["deny"].count("WebFetch"), 1)
        self.assertNotIn("defaultMode", perms, "lean mode must never loosen permissions")
        self.assertIn("Nothing to do", self.run_install("--claude-lean"))
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), mine)

    def test_hook_then_lean_in_two_runs_uninstalls_clean(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-hook")
        self.run_install("--claude-lean")
        data = json.loads(sp.read_text(encoding="utf-8"))
        self.assertIn("role_card_hook.py", json.dumps(data))
        self.assertIn("Edit", data["permissions"]["deny"])
        self.run_uninstall()
        self.assertFalse(sp.exists(), "we created it, so uninstall removes it once it is empty")

    def test_a_hook_the_user_already_had_survives_uninstall(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install()
        sp.parent.mkdir(parents=True, exist_ok=True)
        mine = {"hooks": {"SessionStart": [{"hooks": [
            {"type": "command", "command": "python3 .harness/hooks/role_card_hook.py"}]}]}}
        sp.write_text(json.dumps(mine), encoding="utf-8")
        self.run_install("--claude-hook", "--claude-lean")
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), mine)

    def test_manifest_from_before_lean_tools_still_uninstalls_the_hook(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-hook")
        mp = self.home / ".agent-brain-harness" / "manifest.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        for entry in m["settings"]:
            entry.pop("hook"), entry.pop("deny")
        mp.write_text(json.dumps(m), encoding="utf-8")
        self.run_install("--claude-lean")
        self.run_uninstall()
        self.assertFalse(sp.exists())

    def install_like_v1(self):
        """Lean tools as version 1 left them: the team tools off too, and recorded as ours."""
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-lean")
        mp = self.home / ".agent-brain-harness" / "manifest.json"
        m, data = json.loads(mp.read_text(encoding="utf-8")), json.loads(sp.read_text(encoding="utf-8"))
        old = ["Task", "Agent", "Read", "WebSearch", "SendMessage", "Monitor", "TaskStop"]
        m["settings"][0]["deny"] += old
        data["permissions"]["deny"] += old
        mp.write_text(json.dumps(m), encoding="utf-8")
        return sp, data

    def test_update_gives_back_the_team_tools_version_1_turned_off(self):
        for flags in ((), ("--claude-lean",)):
            sp, data = self.install_like_v1()
            data["permissions"]["deny"].append("Read(**/.env)")
            sp.write_text(json.dumps(data), encoding="utf-8")
            before = sp.read_text(encoding="utf-8")
            self.assertIn("SendMessage", self.run_install("--dry-run", *flags))
            self.assertEqual(sp.read_text(encoding="utf-8"), before, "dry run changed settings")
            self.run_install(*flags)
            deny = json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"]
            self.assertFalse(set(deny) & set(TEAM_TOOLS))
            self.assertIn("Edit", deny)
            self.assertIn("Read(**/.env)", deny)
            self.assertIn("Nothing to do", self.run_install(*flags))
            self.run_uninstall()
            self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Read(**/.env)"]}})
            sp.unlink()

    def test_update_respects_tools_the_user_took_off_the_list_or_denied(self):
        sp, data = self.install_like_v1()
        data["permissions"]["deny"].remove("Skill")
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        self.assertNotIn("Skill", json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"])
        data = json.loads(sp.read_text(encoding="utf-8"))
        data["permissions"]["deny"].append("Read")  # the user's own choice, made after the update
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        self.assertIn("Read", json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"])
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Read"]}})

    def test_only_our_copy_of_a_name_is_removed(self):
        sp, data = self.install_like_v1()
        data["permissions"]["deny"] += ["Read", "Edit"]  # the user's own, next to ours
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Read", "Edit"]}})

    def test_update_never_adds_a_name_version_1_found_already_denied(self):
        sp, data = self.install_like_v1()
        mp = self.home / ".agent-brain-harness" / "manifest.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        m["settings"][0]["deny"].remove("Skill")  # it was the user's own, and the user has since removed it
        m["settings"][0].pop("lean")
        mp.write_text(json.dumps(m), encoding="utf-8")
        data["permissions"]["deny"].remove("Skill")
        sp.write_text(json.dumps(data), encoding="utf-8")
        for flags in ((), ("--claude-hook",)):
            self.run_install(*flags)
            self.assertNotIn("Skill", json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"])

    def test_cut_off_run_is_settled_by_the_next_one(self):
        """Each save on the way fails once; the user then denies Read; the next run must keep that."""
        for nth in (1, 2, 3):
            with self.subTest(save=nth):
                sp, data = self.install_like_v1()
                sp.write_text(json.dumps(data), encoding="utf-8")
                self.cut_off(nth)
                now = json.loads(sp.read_text(encoding="utf-8"))
                if "Read" in now["permissions"]["deny"]:  # settings were not reached: the next run finishes the job
                    self.run_install()
                    now = json.loads(sp.read_text(encoding="utf-8"))
                    self.assertNotIn("Read", now["permissions"]["deny"])
                now["permissions"]["deny"].append("Read")
                sp.write_text(json.dumps(now), encoding="utf-8")
                self.run_install()
                self.assertEqual(json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"].count("Read"), 1)
                self.run_uninstall()
                self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Read"]}})
                sp.unlink()

    def cut_off(self, nth, *args):
        """Run the installer with its nth save failing, as on a full disk."""
        src = str(Path(INSTALL).parent)
        code = ("import sys; sys.path.insert(0, %r); import install; real = install.write_json; n = [0]\n"
                "def w(p, d):\n    n[0] += 1\n    if n[0] == %d: raise OSError('disk full')\n    real(p, d)\n"
                "install.write_json = w; install.main(sys.argv[1:])") % (src, nth)
        r = subprocess.run([sys.executable, "-c", code, "--yes", "--source", src, "--dir", str(self.brain), "--bin", str(self.bin),
                            "--no-path"] + list(args), capture_output=True, text=True, encoding="utf-8", env=self.env,
                           stdin=subprocess.DEVNULL)
        self.assertIn("disk full", r.stderr)

    def test_cut_off_then_edited_before_the_next_run(self):
        sp, data = self.install_like_v1()
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.cut_off(2)  # the settings save
        data["permissions"]["deny"].append("Read(foo)")
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        deny = json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"]
        self.assertFalse(set(deny) & set(TEAM_TOOLS))
        self.assertIn("Read(foo)", deny)

    def test_cut_off_after_the_user_took_one_back(self):
        sp, data = self.install_like_v1()
        data["permissions"]["deny"].remove("Read")
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.cut_off(2)
        data["permissions"]["deny"].append("Read(foo)")
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        self.assertFalse(set(json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"]) & set(TEAM_TOOLS))

    def test_a_name_taken_out_and_put_back_by_the_user_is_theirs(self):
        sp = self.brain / ".claude" / "settings.json"
        for flags in ((), ("--no-claude-lean",), ("--no-claude-lean", "--claude-hook")):
            with self.subTest(flags=flags):
                self.run_install("--claude-lean")
                data = json.loads(sp.read_text(encoding="utf-8"))
                data["permissions"]["deny"].remove("Edit")
                sp.write_text(json.dumps(data), encoding="utf-8")
                self.run_install(*flags)
                data = json.loads(sp.read_text(encoding="utf-8"))
                data["permissions"]["deny"].append("Edit")
                sp.write_text(json.dumps(data), encoding="utf-8")
                self.run_install()
                self.run_uninstall()
                self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Edit"]}})
                sp.unlink()

    def test_update_after_the_user_took_every_name_out(self):
        for gone in (False, True):
            sp, data = self.install_like_v1()
            mp = self.home / ".agent-brain-harness" / "manifest.json"
            m = json.loads(mp.read_text(encoding="utf-8"))
            m["settings"][0].pop("lean")
            mp.write_text(json.dumps(m), encoding="utf-8")
            sp.write_text("{}", encoding="utf-8")
            if gone:
                sp.unlink()
            self.run_install()
            self.run_install()
            self.assertFalse(sp.exists() and json.loads(sp.read_text(encoding="utf-8")))
            self.run_uninstall()

    def test_two_copies_then_one_is_the_users(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-lean")
        data = json.loads(sp.read_text(encoding="utf-8"))
        data["permissions"]["deny"] += ["Read(foo)", "Edit"]
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        sp.write_text('{"permissions": {"deny": ["Read(foo)", "Edit"]}}', encoding="utf-8")
        self.run_install()
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Read(foo)", "Edit"]}})

    def test_first_install_cut_off_then_user_denies_edit(self):
        sp = self.brain / ".claude" / "settings.json"
        self.cut_off(2, "--claude-lean")
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text('{"permissions": {"deny": ["Edit"]}}', encoding="utf-8")
        self.run_install("--claude-lean")
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Edit"]}})

    def test_cut_off_uninstall_run_again_keeps_the_users_copy(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-lean")
        data = json.loads(sp.read_text(encoding="utf-8"))
        data["permissions"]["deny"].append("Edit")
        for nth in (1, 2):
            sp.write_text(json.dumps(data), encoding="utf-8")
            self.cut_off(nth, "--uninstall")
            self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), data)
        record = self.home / ".agent-brain-harness" / "manifest.json"
        kept = record.read_text(encoding="utf-8")  # the record as it was when the settings save came next
        self.run_uninstall()
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(kept, encoding="utf-8")  # cut off after the settings save: the record is still there
        self.run_uninstall()
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {"permissions": {"deny": ["Edit"]}})

    def test_update_that_changes_nothing_still_updates_the_record(self):
        sp, data = self.install_like_v1()
        data["permissions"]["deny"] = [t for t in data["permissions"]["deny"] if t not in TEAM_TOOLS]
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        data["permissions"]["deny"].append("Read")
        sp.write_text(json.dumps(data), encoding="utf-8")
        self.run_install()
        self.assertIn("Read", json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"])

    def test_record_matches_settings_when_a_later_step_fails(self):
        sp, data = self.install_like_v1()
        sp.write_text(json.dumps(data), encoding="utf-8")
        blocker = Path(self.tmp.name) / "a-file"
        blocker.write_text("x", encoding="utf-8")
        r = subprocess.run([sys.executable, INSTALL, "--yes", "--dir", str(self.brain), "--bin", str(blocker), "--no-path"],
                           capture_output=True, text=True, encoding="utf-8", env=self.env, stdin=subprocess.DEVNULL)
        self.assertNotEqual(r.returncode, 0)
        m = json.loads((self.home / ".agent-brain-harness" / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("Read", m["settings"][0]["deny"])
        self.assertNotIn("Read", json.loads(sp.read_text(encoding="utf-8"))["permissions"]["deny"])

    def test_uninstall_keeps_the_record_when_settings_cannot_be_read(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install("--claude-lean")
        good = sp.read_text(encoding="utf-8")
        sp.write_text("{bad", encoding="utf-8")
        self.assertNotIn("Uninstalled.", self.run_uninstall(code=1))
        sp.write_text(good, encoding="utf-8")
        self.run_uninstall()
        self.assertFalse(sp.exists())
        self.assertFalse((self.home / ".agent-brain-harness" / "manifest.json").exists())

    def test_odd_shaped_settings_are_refused_and_left_alone(self):
        sp = self.brain / ".claude" / "settings.json"
        self.run_install()
        sp.parent.mkdir(parents=True, exist_ok=True)
        for bad in ('{"hooks": null}', '{"hooks": {"SessionStart": {}}}', '{"permissions": []}',
                    '{"permissions": {"deny": "Read"}}', "[]"):
            sp.write_text(bad, encoding="utf-8")
            for flag in ("--claude-hook", "--claude-lean"):
                r = subprocess.run([sys.executable, INSTALL, "--yes", "--dir", str(self.brain), "--bin", str(self.bin),
                                    "--no-path", flag], capture_output=True, text=True, encoding="utf-8",
                                   env=self.env, stdin=subprocess.DEVNULL)
                self.assertNotEqual(r.returncode, 0, bad + flag)
                self.assertNotIn("Traceback", r.stdout + r.stderr, bad + flag)
                self.assertEqual(sp.read_text(encoding="utf-8"), bad)

    def test_bad_settings_json_is_left_alone(self):
        (self.brain / ".claude").mkdir(parents=True)
        sp = self.brain / ".claude" / "settings.json"
        sp.write_text("{bad", encoding="utf-8")
        r = subprocess.run([sys.executable, INSTALL, "--yes", "--dir", str(self.brain), "--bin", str(self.bin),
                            "--no-path", "--claude-hook"], capture_output=True, text=True, encoding="utf-8",
                           env=self.env, stdin=subprocess.DEVNULL)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(sp.read_text(encoding="utf-8"), "{bad")

    @unittest.skipIf(os.name == "nt", "shell rc PATH block is POSIX only; the Windows registry path is not run in tests")
    def test_path_block_added_and_removed(self):
        rc = self.home / ".zshrc"
        rc.write_text("export FOO=1\n", encoding="utf-8")
        r = subprocess.run([sys.executable, INSTALL, "--yes", "--dir", str(self.brain), "--bin", str(self.bin)],
                           capture_output=True, text=True, encoding="utf-8", env=dict(self.env, PATH="/usr/bin:/bin"),
                           stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("agent-brain-harness >>>", rc.read_text(encoding="utf-8"))
        self.run_uninstall()
        self.assertEqual(rc.read_text(encoding="utf-8"), "export FOO=1\n")

    def test_typed_confirmation_is_required_to_delete_the_brain(self):
        self.run_install()
        self.run_uninstall()  # --yes: never deletes
        self.assertTrue(self.brain.is_dir())


if __name__ == "__main__":
    unittest.main()
