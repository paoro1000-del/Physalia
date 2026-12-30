import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app


class PortableLaunchTests(unittest.TestCase):
    def test_double_click_opens_browser_and_preserves_config_on_update(self):
        with (tempfile.TemporaryDirectory() as profile,
              patch.dict(os.environ, LOCALAPPDATA=profile),
              patch.object(app.sys, "frozen", True, create=True),
              patch.object(app.sys, "argv", ["Physalia.exe"]),
              patch.object(app, "LocalThreadingHTTPServer") as server,
              patch.object(app, "configure_logging") as logging,
              patch.object(app.webbrowser, "open") as browser):
            server.return_value.server_port = 8765
            app.main()
            browser.assert_called_once_with("http://127.0.0.1:8765/")
            data = Path(profile) / "Physalia"
            config = data / "app_config.json"
            logging.assert_called_once_with(config, data / "logs")
            self.assertEqual(json.loads(config.read_text()), {"port": 8765, "log_level": "INFO"})
            custom = '{"port": 8801, "log_level": "WARNING"}'
            config.write_text(custom)
            app.main()
            server.assert_called_with(("127.0.0.1", 8801), app.Handler)
            self.assertEqual(config.read_text(), custom)

    def test_source_launch_uses_project_directory(self):
        self.assertEqual(app.data_directory(), app.STATIC.parent)
