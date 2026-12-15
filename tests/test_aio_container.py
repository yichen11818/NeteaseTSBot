from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def _load_aio_entrypoint():
    spec = importlib.util.spec_from_file_location("aio_entrypoint", ROOT / "docker" / "aio-entrypoint.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class AioContainerTests(unittest.TestCase):
    def test_aio_supervisor_default_services_teamspeak_without_ncm(self):
        aio = _load_aio_entrypoint()
        specs = aio.build_service_specs({
            "TSBOT_VOICE_CONFIG_FILE": "/nonexistent/voice-service.json",
            "TSBOT_ENABLE_NCM_API": "false",
        })
        names = [s.name for s in specs]
        self.assertEqual(["voice-service", "backend", "bot-manager", "nginx"], names)
        voice = specs[0]
        self.assertEqual(("/usr/local/bin/voice-service", "127.0.0.1:50051"), voice.cmd)

    def test_aio_supervisor_enables_ncm_api_and_strips_proxy_env(self):
        aio = _load_aio_entrypoint()
        specs = aio.build_service_specs({
            "TSBOT_VOICE_CONFIG_FILE": "/nonexistent/voice-service.json",
            "TSBOT_ENABLE_NCM_API": "true",
            "http_proxy": "http://127.0.0.1:7890",
            "https_proxy": "http://127.0.0.1:7890",
            "HTTP_PROXY": "http://127.0.0.1:7890",
            "HTTPS_PROXY": "http://127.0.0.1:7890",
            "no_proxy": "localhost",
            "NO_PROXY": "localhost",
        })
        names = [s.name for s in specs]
        self.assertEqual(["ncm-api", "voice-service", "backend", "bot-manager", "nginx"], names)
        ncm = specs[0]
        self.assertEqual("node", ncm.cmd[0])
        self.assertIn("@mf-creations/neteasecloudmusicapi/app.js", ncm.cmd[1])
        self.assertEqual("127.0.0.1", ncm.env["HOST"])
        self.assertEqual("3000", ncm.env["PORT"])
        for var in aio.PROXY_ENV_VARS:
            self.assertNotIn(var, ncm.env)

    def test_aio_supervisor_switches_to_discord_driver_from_voice_config_file(self):
        aio = _load_aio_entrypoint()
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "voice-service.json"
            cfg.write_text(json.dumps({"TSBOT_VOICE_DRIVER": "discord"}), encoding="utf-8")
            specs = aio.build_service_specs({
                "TSBOT_VOICE_CONFIG_FILE": str(cfg),
                "TSBOT_VOICE_DRIVER": "teamspeak",
            })
        voice = next(s for s in specs if s.name == "voice-service")
        self.assertEqual("discord_voice", voice.cmd[2])
        self.assertEqual("127.0.0.1:50051", voice.cmd[3])

    def test_aio_compose_dockerfile_nginx_and_workflow_consistency(self):
        compose = yaml.safe_load((ROOT / "docker-compose.aio.yml").read_text(encoding="utf-8"))
        svc = compose["services"]["tsbot"]
        self.assertIn("neteasetsbot}-aio", svc["image"])
        self.assertEqual("docker/Dockerfile.aio", svc["build"]["dockerfile"])
        self.assertEqual(["${TSBOT_WEB_PORT:-8080}:8080"], svc["ports"])
        self.assertIn("TSBOT_ENABLE_NCM_API", svc["environment"])

        dockerfile = (ROOT / "docker" / "Dockerfile.aio").read_text(encoding="utf-8")
        self.assertIn("@mf-creations/neteasecloudmusicapi", dockerfile)
        self.assertIn("node:22-bookworm-slim", dockerfile)
        self.assertIn("nginx -t", dockerfile)
        self.assertIn("aio-entrypoint.py", dockerfile)

        nginx_conf = (ROOT / "docker" / "nginx-aio.conf").read_text(encoding="utf-8")
        self.assertIn("http://127.0.0.1:8009/", nginx_conf)
        self.assertIn("http://127.0.0.1:8009/events", nginx_conf)
        self.assertIn("http://127.0.0.1:8008/api/manager/", nginx_conf)
        self.assertIn("http://127.0.0.1:8008/servers.json", nginx_conf)

        workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "docker-publish.yml").read_text(encoding="utf-8"))
        pr_services = {item["service"] for item in workflow["jobs"]["build-pr"]["strategy"]["matrix"]["include"]}
        build_aio_arches = {
            item["arch"]
            for item in workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
            if item["service"] == "aio"
        }
        publish_services = {item["service"] for item in workflow["jobs"]["publish"]["strategy"]["matrix"]["include"]}
        self.assertIn("aio", pr_services)
        self.assertEqual({"amd64", "arm64"}, build_aio_arches)
        self.assertIn("aio", publish_services)


if __name__ == "__main__":
    unittest.main()
