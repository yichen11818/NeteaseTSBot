import importlib.util
from pathlib import Path
import tempfile
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.standalone_app import create_standalone_app


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, Path(rel_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class StandaloneAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        dist = root / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<html><body>TSBot SPA</body></html>", encoding="utf-8")
        (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
        (root / "secret.txt").write_text("do-not-leak", encoding="utf-8")

        dummy_api = FastAPI()

        @dummy_api.get("/features")
        def features():
            return {"ok": True, "route": "/features"}

        @dummy_api.get("/external/status")
        def ext_status():
            return {"external": True}

        @dummy_api.post("/queue/add")
        def queue_add():
            return {"added": True}

        self.client = TestClient(create_standalone_app(api_app=dummy_api, web_dist_dir=dist))

    def test_serves_spa_index_assets_and_blocks_traversal(self):
        r_root = self.client.get("/")
        self.assertEqual(200, r_root.status_code)
        self.assertIn("TSBot SPA", r_root.text)
        self.assertEqual("no-cache", r_root.headers.get("cache-control"))

        r_spa = self.client.get("/settings")
        self.assertEqual(200, r_spa.status_code)
        self.assertIn("TSBot SPA", r_spa.text)

        r_asset = self.client.get("/assets/app.js")
        self.assertEqual(200, r_asset.status_code)
        self.assertIn("immutable", r_asset.headers.get("cache-control", ""))

        r_missing_asset = self.client.get("/assets/missing.js")
        self.assertEqual(404, r_missing_asset.status_code)

        r_traversal = self.client.get("/%2e%2e/secret.txt")
        self.assertNotIn("do-not-leak", r_traversal.text)

    def test_proxies_api_prefix_and_direct_backend_routes(self):
        r_api = self.client.get("/api/features")
        self.assertEqual(200, r_api.status_code)
        self.assertEqual({"ok": True, "route": "/features"}, r_api.json())

        r_ext = self.client.get("/external/status")
        self.assertEqual(200, r_ext.status_code)
        self.assertEqual({"external": True}, r_ext.json())

        r_post = self.client.post("/api/queue/add")
        self.assertEqual(200, r_post.status_code)
        self.assertEqual({"added": True}, r_post.json())


class PortableLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.launcher = _load_module("portable_launcher", "scripts/portable_launcher.py")
        cls.renderer = _load_module("render_release_notes", "scripts/render_release_notes.py")

    def test_standard_and_full_windows_service_specs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bin").mkdir()
            (root / "bin" / "voice-service.exe").write_bytes(b"MZ")
            (root / "tsbot.env").write_text('export TSBOT_WEB_PORT="9090"\n', encoding="utf-8")

            # Standard edition (no bundled node / ncm-api)
            specs, meta = self.launcher.build_portable_services(
                root,
                env={},
                python_exe=r"C:\tsbot\runtime\python\python.exe",
                is_windows=True,
            )
            self.assertEqual(["voice-service", "backend", "bot-manager"], [s.name for s in specs])
            self.assertEqual("9090", meta["port"])
            self.assertEqual("false", meta["ncm_enabled"])
            self.assertIn(str(root / "bin"), specs[0].env["PATH"])
            self.assertEqual("true", specs[2].env.get("TSBOT_MANAGER_SERVE_WEB"))
            self.assertEqual("portable", specs[2].env.get("TSBOT_MANAGER_MODE"))

            # Full edition (adds bundled node.exe + @mf-creations/neteasecloudmusicapi)
            (root / "runtime" / "node").mkdir(parents=True)
            (root / "runtime" / "node" / "node.exe").write_bytes(b"MZ")
            ncm_entry = root / "runtime/ncm-api/node_modules/@mf-creations/neteasecloudmusicapi/app.js"
            ncm_entry.parent.mkdir(parents=True)
            ncm_entry.write_text("// stub", encoding="utf-8")

            specs_full, meta_full = self.launcher.build_portable_services(
                root,
                env={
                    "HTTP_PROXY": "http://bad-proxy:8080",
                    "https_proxy": "http://bad-proxy:8080",
                    "TSBOT_NETEASE_RANDOM_CN_IP": "true",
                },
                python_exe=r"C:\tsbot\runtime\python\python.exe",
                is_windows=True,
            )
            self.assertEqual(["ncm-api", "voice-service", "backend", "bot-manager"], [s.name for s in specs_full])
            self.assertEqual("true", meta_full["ncm_enabled"])
            ncm = specs_full[0]
            self.assertNotIn("HTTP_PROXY", ncm.env)
            self.assertNotIn("https_proxy", ncm.env)
            self.assertEqual("true", ncm.env.get("ENABLE_RANDOM_CN_IP"))
            backend = specs_full[2]
            self.assertEqual("http://127.0.0.1:3000/", backend.env.get("TSBOT_NETEASE_API_BASE"))

            # Switching driver via logs/voice-service.json picks discord_voice
            (root / "logs").mkdir()
            (root / "logs" / "voice-service.json").write_text('{"TSBOT_VOICE_DRIVER":"discord"}', encoding="utf-8")
            specs_dc, meta_dc = self.launcher.build_portable_services(
                root,
                env={"TSBOT_ENABLE_NCM_API": "false"},
                python_exe=r"C:\tsbot\runtime\python\python.exe",
                is_windows=True,
            )
            self.assertEqual(["voice-service", "backend", "bot-manager"], [s.name for s in specs_dc])
            self.assertEqual("discord", meta_dc["driver"])
            self.assertEqual("-m", specs_dc[0].cmd[1])
            self.assertEqual("discord_voice", specs_dc[0].cmd[2])

    def test_render_release_notes_lists_all_packages_links_and_changelog(self):
        rendered = self.renderer.render_release_notes(
            "v1.5.0",
            notes_markdown="## 新特性\n- Windows 绿色一键包",
        )
        for token in (
            "tsbot-v1.5.0-windows-x64-full.zip",
            "tsbot-v1.5.0-windows-x64-portable.zip",
            "tsbot-v1.5.0-linux-amd64.tar.gz",
            "tsbot-v1.5.0-linux-arm64.tar.gz",
            "tsbot-v1.5.0-deploy-bundle.zip",
            "SHA256SUMS.txt",
            "https://yichen11818.github.io/NeteaseTSBot/",
            "https://yichen11818.github.io/NeteaseTSBot/demo/",
            "yumi118/neteasetsbot-aio:v1.5.0",
            "ghcr.io/yichen11818/neteasetsbot-aio:v1.5.0",
            "moefurina/neteasecloudmusicapi:latest",
            "Windows 绿色一键包",
        ):
            self.assertIn(token, rendered)
        # Changelog must appear before installation & download sections.
        self.assertLess(rendered.index("## 新特性"), rendered.index("## 📦 安装包与下载选型"))
        self.assertLess(rendered.index("## 📦 安装包与下载选型"), rendered.index("## 🚀 快速安装与容器镜像"))
