from __future__ import annotations

from pathlib import Path
import unittest
import yaml


ROOT = Path(__file__).resolve().parents[1]
APPSTORES = ROOT / "deploy" / "appstores"


class AppStoreManifestTests(unittest.TestCase):
    def test_1panel_manifest_and_compose_consistency(self):
        base = APPSTORES / "1panel" / "tsbot"
        self.assertTrue((base / "logo.png").is_file())
        self.assertGreater((base / "logo.png").stat().st_size, 500)
        self.assertTrue((base / "README.md").is_file())
        self.assertTrue((base / "README_en.md").is_file())

        meta = yaml.safe_load((base / "data.yml").read_text(encoding="utf-8"))["additionalProperties"]
        self.assertEqual("tsbot", meta["key"])
        self.assertIn("amd64", meta["architectures"])
        self.assertIn("arm64", meta["architectures"])

        form = yaml.safe_load((base / "latest" / "data.yml").read_text(encoding="utf-8"))["additionalProperties"]["formFields"]
        env_keys = {field["envKey"] for field in form}
        compose_text = (base / "latest" / "docker-compose.yml").read_text(encoding="utf-8")
        compose = yaml.safe_load(compose_text)

        self.assertTrue(compose["networks"]["1panel-network"]["external"])
        self.assertIn("backend", compose["services"]["tsbot-backend"]["networks"]["tsbot-internal"]["aliases"])
        self.assertIn("voice-service", compose["services"]["tsbot-voice"]["networks"]["tsbot-internal"]["aliases"])
        self.assertNotIn("ports", compose["services"]["tsbot-voice"])
        for key in env_keys:
            self.assertIn(key, compose_text, f"1Panel form envKey {key} missing from docker-compose.yml")

    def test_casaos_manifest_valid_and_bilingual(self):
        path = APPSTORES / "casaos" / "tsbot" / "docker-compose.yml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertNotIn("ports", data["services"]["voice-service"])
        self.assertEqual("", data["services"]["backend"]["environment"]["TSBOT_COOKIE_KEY"])
        x = data["x-casaos"]
        self.assertEqual("io.github.yichen11818.tsbot", x["id"])
        self.assertEqual("web", x["main"])
        self.assertIn("en_US", x["title"])
        self.assertIn("zh_CN", x["title"])
        self.assertIn("amd64", x["architectures"])
        self.assertIn("arm64", x["architectures"])

    def test_nas_and_unraid_compose_keep_voice_internal(self):
        for rel in (
            "nas/docker-compose.nas.yml",
            "unraid/docker-compose.unraid.yml",
        ):
            with self.subTest(file=rel):
                data = yaml.safe_load((APPSTORES / rel).read_text(encoding="utf-8"))
                self.assertNotIn("ports", data["services"]["voice-service"])
                self.assertEqual(
                    "voice-service:50051",
                    data["services"]["backend"]["environment"]["TSBOT_VOICE_GRPC_ADDR"],
                )
                self.assertIn("8080:8080", data["services"]["web"]["ports"])


if __name__ == "__main__":
    unittest.main()
