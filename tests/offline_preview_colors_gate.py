"""Offline preview-color preflight. Never launches a lock screen or touches system config."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(os.environ["GATE_ROOT"])
SCRIPT = ROOT / "preview.sh"
BASE = """background {
    color = rgba(12, 34, 56, 0.7)
}
input-field {
    outer_color = rgba(aabbccdd)
}
label {
    color = rgb(abcdef)
    text = Fictional decorative example
}
"""
class ColorPreflight(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        # Refuse any unexpected attempt to launch a compositor helper.
        self.fake_bin = self.dir / "bin"
        self.fake_bin.mkdir()
        stub = self.fake_bin / "hyprlock"
        stub.write_text("#!/bin/sh\nprintf 'NO LOCK SCREEN ALLOWED\\n' >&2\nexit 99\n")
        stub.chmod(0o700)
        self.config = self.dir / "fictional-preview.conf"
        self.env = {"PATH":str(self.fake_bin)+":/usr/bin:/bin", "LC_ALL":"C.UTF-8"}

    def run_check(self, content=BASE):
        self.config.write_text(content)
        before = hashlib.sha256(self.config.read_bytes()).hexdigest()
        result = subprocess.run(["/bin/bash", str(SCRIPT), "--check", str(self.config)],
                                env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(hashlib.sha256(self.config.read_bytes()).hexdigest(), before)
        self.assertNotIn("NO LOCK SCREEN ALLOWED", result.stderr)
        return result

    def succeeds(self, content=BASE):
        result = self.run_check(content)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def fails(self, content):
        result = self.run_check(content)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[FAIL]", result.stderr)
        return result

    def test_numeric_and_hex_examples_pass(self):
        self.succeeds()

    def test_multiple_gradient_functions_pass(self):
        self.succeeds(BASE.replace("rgba(aabbccdd)", "rgba(aabbccdd) rgba(11223344) 45deg"))

    def test_full_line_color_example_comment_is_not_parsed(self):
        self.succeeds(BASE + "# unfinished illustration rgba(\n")

    def test_inline_comment_is_not_parsed_as_color(self):
        self.succeeds(BASE.replace("rgb(abcdef)", "rgb(abcdef) # sketch rgba("))

    def test_label_words_are_not_color_configuration(self):
        self.succeeds(BASE.replace("Fictional decorative example", "Example showing the word rgba("))

    def test_unclosed_color_function_is_rejected(self):
        self.fails(BASE.replace("rgba(aabbccdd)", "rgba(aabbccdd"))

    def test_nested_color_function_is_rejected(self):
        self.fails(BASE.replace("rgba(aabbccdd)", "rgba(rgb(aabbcc))"))

    def test_unclosed_second_gradient_function_is_rejected(self):
        self.fails(BASE.replace("rgba(aabbccdd)", "rgba(aabbccdd) rgba(11223344"))

    def test_failure_reports_line_number_without_value_echo(self):
        result=self.fails(BASE.replace("rgba(aabbccdd)", "rgba(example-fictitious"))
        self.assertRegex(result.stderr,r"line \d+")
        self.assertNotIn("example-fictitious",result.stderr)

    def test_success_truthfully_states_limited_preflight(self):
        result=self.succeeds()
        self.assertIn("not full compositor syntax validation",result.stdout.lower())
        self.assertNotIn("Color formats valid.",result.stdout)

    def test_check_help_describes_its_actual_scope(self):
        result=subprocess.run(["/bin/bash",str(SCRIPT),"--help"],env=self.env,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,0)
        self.assertIn("required sections and color delimiters",result.stdout)

if __name__=="__main__":
    unittest.main(verbosity=2)
