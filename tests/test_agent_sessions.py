"""Secret Service setup, Claude Desktop launcher flag and Antigravity app limits."""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "config/hypr/scripts"


def load(name, path):
  loader = importlib.machinery.SourceFileLoader(name, str(path))
  spec = importlib.util.spec_from_loader(name, loader)
  module = importlib.util.module_from_spec(spec)
  loader.exec_module(module)
  return module


class SecretsTests(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.root = Path(self.tmp.name)
    self.mod = load("bwm_secrets_test", SCRIPTS / "bwm-secrets.py")
    self.mod.SERVICE = self.root / "data/dbus-1/services/org.freedesktop.secrets.service"
    self.mod.SYSTEM_DIRS = [self.root / "system"]
    self.mod.LAUNCHER = self.root / "bin/claude-desktop"
    self.mod.UPDATER = self.root / "bin/update-claude-desktop"
    self.mod.bus_owner_command = lambda: ""
    self.mod.subprocess = mock.Mock()

  def tearDown(self):
    self.tmp.cleanup()

  def test_registers_ksecretd_once(self):
    with mock.patch.object(Path, "exists", lambda p: True if str(p) == "/usr/bin/ksecretd" else os.path.exists(p)):
      first = self.mod.setup()
      second = self.mod.setup()
    self.assertEqual(first["provider"], "ksecretd")
    self.assertTrue(first["changed"])
    self.assertFalse(second["changed"])
    self.assertIn("Exec=/usr/bin/ksecretd", self.mod.SERVICE.read_text())

  def test_respects_other_provider(self):
    (self.root / "system").mkdir()
    (self.root / "system/org.freedesktop.secrets.service").write_text("[D-BUS Service]\nExec=/usr/bin/gnome-keyring-daemon\n")
    self.assertEqual(self.mod.setup()["provider"], "external")
    self.assertFalse(self.mod.SERVICE.exists())

  def test_user_file_is_not_replaced(self):
    self.mod.SERVICE.parent.mkdir(parents=True)
    self.mod.SERVICE.write_text("[D-BUS Service]\nExec=/usr/bin/keepassxc\n")
    self.assertEqual(self.mod.setup()["provider"], "external")
    self.assertIn("keepassxc", self.mod.SERVICE.read_text())

  def test_launcher_and_template_get_flag_once(self):
    self.mod.LAUNCHER.parent.mkdir()
    self.mod.LAUNCHER.write_text('#!/bin/sh\nexec "/x/claude-desktop/app/claude-desktop" --ozone-platform-hint=auto "$@"\n')
    self.mod.UPDATER.write_text('content = f"""#!/bin/sh\nexec "{real_binary}" --ozone-platform-hint=auto "$@"\n"""\n')
    self.mod.LAUNCHER.chmod(0o755)
    self.assertEqual(set(self.mod.launchers().values()), {True})
    self.assertEqual(set(self.mod.launchers().values()), {False})
    for path in (self.mod.LAUNCHER, self.mod.UPDATER):
      self.assertEqual(path.read_text().count("--password-store=gnome-libsecret"), 1)
    self.assertTrue(os.access(self.mod.LAUNCHER, os.X_OK))


class AntigravityAppTests(unittest.TestCase):
  def setUp(self):
    os.environ.setdefault("OMARCHY_PATH", str(Path.home() / ".config/hypr/omarchy"))
    sys.dont_write_bytecode = True
    self.mod = load("agy_usage_test", SCRIPTS / "omarchy-shims/omarchy-agent-usage-agy")

  def status(self, configs):
    return {"userStatus": {"email": "a@b", "planStatus": {"planInfo": {"planName": "Pro", "teamsTier": "TEAMS_TIER_PRO"}},
                           "cascadeModelConfigData": {"clientModelConfigs": configs}}}

  def test_groups_models_by_family_with_soonest_reset(self):
    configs = [
      {"label": "Gemini 4 Neon (High)", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-16T00:30:30Z"}},
      {"label": "Gemini 4 Carbon (Low)", "quotaInfo": {"remainingFraction": 0.4, "resetTime": "2026-12-16T00:30:30Z"}},
      {"label": "Claude Opus 5.5 (Low)", "quotaInfo": {"remainingFraction": 1, "resetTime": "2026-12-16T01:08:21Z"}},
    ]
    def post(port, csrf, endpoint):
      if endpoint == self.mod.APP_STATUS:
        return self.status(configs)
      raise self.mod.HttpError()
    with mock.patch.object(self.mod, "app_servers", return_value=[(1234, "csrf")]), \
         mock.patch.object(self.mod, "app_post", side_effect=post):
      answer = self.mod.app_status()
    self.assertEqual(answer["tier"], "Pro")
    self.assertEqual([l["title"] for l in answer["limits"]], ["Session", "Claude/GPT Session"])
    self.assertAlmostEqual(answer["limits"][0]["percent"], 0.6)
    self.assertEqual(answer["limits"][1]["percent"], 0.0)
    self.assertTrue(answer["limits"][0]["resetsAt"].startswith("2026-12-16T00:30:30"))

  def test_quota_summary_adds_weekly_windows(self):
    summary = {"response": {"groups": [
      {"displayName": "Gemini Models", "buckets": [
        {"bucketId": "gemini-weekly", "window": "weekly", "remainingFraction": 0.8, "resetTime": "2026-12-21T23:54:32Z"},
        {"bucketId": "gemini-5h", "window": "5h", "remainingFraction": 0.45, "resetTime": "2026-12-16T00:30:30Z"}]},
      {"displayName": "Claude and GPT models", "buckets": [
        {"bucketId": "3p-weekly", "window": "weekly", "remainingFraction": 1},
        {"bucketId": "3p-5h", "window": "5h", "remainingFraction": 1}]}]}}
    def post(port, csrf, endpoint):
      return self.status([]) if endpoint == self.mod.APP_STATUS else summary
    with mock.patch.object(self.mod, "app_servers", return_value=[(1234, "csrf")]), \
         mock.patch.object(self.mod, "app_post", side_effect=post):
      limits = self.mod.app_status()["limits"]
    self.assertEqual([l["title"] for l in limits], ["Session", "Weekly", "Claude/GPT Weekly", "Claude/GPT Session"])
    self.assertTrue(limits[1]["resetsAt"].startswith("2026-12-21T23:54:32"))
    self.assertAlmostEqual(limits[1]["percent"], 0.2)

  def test_banked_resets_like_codex_free_resets(self):
    quota = {"bankedResets": [
      {"resetId": "a", "remainingCount": 2, "expireTime": "2099-01-10T00:00:00Z", "claimable": True},
      {"resetId": "b", "expireTime": "2099-01-05T00:00:00Z"},
      {"resetId": "c", "remainingCount": 1, "expireTime": "2000-01-01T00:00:00Z"},
      {"resetId": "d", "remainingCount": 0}]}
    credits = self.mod.banked_resets(quota)
    self.assertEqual(credits["available"], 3)
    self.assertTrue(credits["nextExpiresAt"].startswith("2099-01-05"))
    self.assertIsNone(self.mod.banked_resets({"groups": []}))

  def test_no_server_means_no_answer(self):
    with mock.patch.object(self.mod, "app_servers", return_value=[]):
      self.assertIsNone(self.mod.app_status())


class ClaudeDesktopHistoryTests(unittest.TestCase):
  def setUp(self):
    os.environ.setdefault("OMARCHY_PATH", str(Path.home() / ".config/hypr/omarchy"))
    sys.dont_write_bytecode = True
    self.mod = load("claude_usage_test", SCRIPTS / "omarchy-shims/omarchy-agent-usage-claude")
    self.tmp = tempfile.TemporaryDirectory()
    self.home = Path(self.tmp.name)
    (self.home / ".config/Claude").mkdir(parents=True)

  def tearDown(self):
    self.tmp.cleanup()

  def write(self, samples):
    import json
    (self.home / ".config/Claude/plan-usage-history.json").write_text(json.dumps({"version": 2, "samples": samples}))

  def test_desktop_samples_answer_without_claude_code(self):
    import time
    now = int(time.time() * 1000)
    self.write([{"t": now - 3_600_000, "u": {"fh": 90, "sd": 50}}, {"t": now - 60_000, "u": {"fh": 21, "sd": 7}}])
    kept = [{"label": "Session (5-hour)", "percent": 0.5, "resetsAt": "2099-01-01T00:00:00+00:00"},
            {"label": "Weekly (7-day)", "percent": 0.5, "resetsAt": "2000-01-01T00:00:00+00:00"}]
    with mock.patch.object(Path, "home", return_value=self.home):
      limits, at = self.mod.desktop_history_limits(kept)
    self.assertEqual(at, now - 60_000)
    self.assertEqual(limits[0], {"label": "Session (5-hour)", "percent": 0.21, "resetsAt": "2099-01-01T00:00:00+00:00"})
    self.assertEqual(limits[1], {"label": "Weekly (7-day)", "percent": 0.07})

  def test_no_history_means_no_answer(self):
    with mock.patch.object(Path, "home", return_value=self.home):
      self.assertIsNone(self.mod.desktop_history_limits([]))


if __name__ == "__main__":
  unittest.main()
