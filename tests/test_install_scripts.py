from __future__ import annotations

from pathlib import Path
import subprocess
import unittest
import yaml


ROOT = Path(__file__).resolve().parents[1]


class InstallScriptsAndNcmApiTests(unittest.TestCase):
    def test_shell_scripts_have_lf_line_endings_and_bash_shebang(self):
        for rel in (
            "scripts/install.sh",
            "scripts/update.sh",
            "scripts/local/setup.sh",
            "scripts/local/run-backend.sh",
            "scripts/local/run-web.sh",
            "scripts/local/run-voicemake.sh",
            "scripts/local/nohup-start.sh",
            "scripts/local/nohup-stop.sh",
            "scripts/local/nohup-status.sh",
        ):
            with self.subTest(script=rel):
                raw = (ROOT / rel).read_bytes()
                self.assertNotIn(b"\r\n", raw, f"{rel} must use LF line endings for Linux/macOS")
                self.assertTrue(raw.startswith(b"#!/usr/bin/env bash\n"))

    def test_repo_root_stays_clean_of_loose_scripts_and_dockerfiles(self):
        for forbidden in (
            "setup.sh",
            "run-backend.sh",
            "run-web.sh",
            "run-voicemake.sh",
            "nohup-start.sh",
            "Dockerfile.backend",
            "Dockerfile.web",
            "Dockerfile.voice-service",
            "Dockerfile.discord-voice",
            "LOGGING.md",
        ):
            self.assertFalse((ROOT / forbidden).exists(), f"{forbidden} should live in its organized subdirectory")

    def test_install_scripts_support_both_registries_and_netease_wiring(self):
        sh_text = (ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
        ps_text = (ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
        for text, name in ((sh_text, "install.sh"), (ps_text, "install.ps1")):
            with self.subTest(script=name):
                self.assertIn("yumi118", text)
                self.assertIn("yichen11818", text)
                self.assertIn("ghcr.io", text)
                self.assertIn("moefurina/neteasecloudmusicapi:latest", text)
                self.assertIn("http://ncm-api:3000/", text)
                self.assertIn("docker-compose.prebuilt.yml", text)
                self.assertIn("docker-compose.discord.yml", text)
                self.assertIn("initial-admin-password.txt", text)

    def test_standalone_ncm_api_compose_is_valid_and_clears_proxy_vars(self):
        compose_path = ROOT / "deploy" / "ncm-api" / "docker-compose.yml"
        readme_path = ROOT / "deploy" / "ncm-api" / "README.md"
        self.assertTrue(compose_path.is_file())
        self.assertTrue(readme_path.is_file())

        data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
        ncm = data["services"]["ncm-api"]
        self.assertIn("moefurina/neteasecloudmusicapi:latest", ncm["image"])
        self.assertIn("healthcheck", ncm)
        env = ncm["environment"]
        for var in ("http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"):
            self.assertEqual("", env[var])

        readme = readme_path.read_text(encoding="utf-8")
        self.assertIn("MFC-Creations/NeteaseCloudMusicApi", readme)
        self.assertIn("Binaryify/NeteaseCloudMusicApi", readme)

    def test_powershell_install_script_syntax_valid(self):
        ps_path = ROOT / "scripts" / "install.ps1"
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    (
                        f"$errors = $null; "
                        f"[System.Management.Automation.Language.Parser]::ParseFile('{ps_path}', [ref]$null, [ref]$errors) | Out-Null; "
                        f"if ($errors.Count -gt 0) {{ $errors | ForEach-Object {{ Write-Error $_.Message }}; exit 1 }}"
                    ),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except FileNotFoundError:
            self.skipTest("powershell not available on this platform")
        self.assertEqual(0, proc.returncode, f"PowerShell syntax errors: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
