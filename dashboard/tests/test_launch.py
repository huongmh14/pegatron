"""Run from dashboard/: .venv/Scripts/python -m unittest discover -s tests -p test_launch.py -v"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen


class LauncherTests(unittest.TestCase):
    def test_shutdown_releases_ports_and_can_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            # Reserve distinct ports together before handing them to the launcher.
            with socket.socket() as web, socket.socket() as broker:
                web.bind(("127.0.0.1", 0))
                broker.bind(("127.0.0.1", 0))
                web_port, mqtt_port = web.getsockname()[1], broker.getsockname()[1]
            env = os.environ | {"PEGATRON_WEB_PORT": str(web_port), "PEGATRON_MQTT_PORT": str(mqtt_port),
                                "PEGATRON_DB": str(Path(temp) / "test.sqlite3"), "PYTHONUTF8": "1"}
            url = f"http://127.0.0.1:{web_port}"
            for attempt in range(2):
                with (Path(temp) / f"launch-{attempt}.log").open("w+", encoding="utf8") as log:
                    process = subprocess.Popen([sys.executable, "launch.py", "--sim", "--no-browser"],
                                               cwd=Path(__file__).resolve().parents[1], env=env,
                                               stdin=subprocess.DEVNULL, stdout=log, stderr=log)
                    try:
                        deadline = time.monotonic() + 30
                        while time.monotonic() < deadline:
                            if process.poll() is not None:
                                log.seek(0)
                                self.fail(log.read()[-4000:])
                            try:
                                with urlopen(url + "/api/status", timeout=0.5) as response:
                                    status = json.load(response)
                                if status["online"]:
                                    break
                            except OSError:
                                pass
                            time.sleep(0.1)
                        else:
                            self.fail("Launcher did not become online")
                        self.assertTrue(status["shutdown_available"])
                        request = Request(url + "/api/shutdown", data=b"{}",
                                          headers={"Content-Type": "application/json", "Origin": url})
                        with urlopen(request, timeout=3) as response:
                            self.assertEqual(response.status, 202)
                        self.assertEqual(process.wait(timeout=12), 0)
                        for port in (web_port, mqtt_port):
                            with socket.socket() as connection:
                                connection.settimeout(0.5)
                                self.assertNotEqual(connection.connect_ex(("127.0.0.1", port)), 0,
                                                    f"Port {port} still occupied")
                    finally:
                        if process.poll() is None:
                            if os.name == "nt":
                                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                            else:
                                process.terminate()
                            process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
