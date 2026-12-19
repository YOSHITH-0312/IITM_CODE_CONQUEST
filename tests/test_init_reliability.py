import io
import unittest
from unittest.mock import patch
from submission import bot as bot_mod

class InitReadyTests(unittest.TestCase):
    def test_invalid_init_fails_on_stderr_without_emitting_ready(self):
        source = chr(10).join(["INIT 0 2 8 8 100", "CONFIG 0", "VAULTS 1", "1 6 6", "END", ""])
        fake_in, fake_out, fake_err = io.StringIO(source), io.StringIO(), io.StringIO()
        with patch.object(bot_mod.sys, "stdin", fake_in), patch.object(bot_mod.sys, "stdout", fake_out), patch.object(bot_mod.sys, "stderr", fake_err):
            bot_mod.main()
        self.assertEqual(fake_out.getvalue(), "")
        self.assertIn("FATAL INIT", fake_err.getvalue())
        self.assertNotIn("READY", fake_err.getvalue())

if __name__ == "__main__":
    unittest.main()
