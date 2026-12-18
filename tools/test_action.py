"""No network calls. Verify the Actions ledger does not expose private links."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate


class Response(io.BytesIO):
    headers = {"Location":"https://www.googleapis.com/mock"}


class TestAction(unittest.TestCase):
    @patch.dict(os.environ, {"GITHUB_RUN_ID":"234",
        "YOUTUBE_CREDENTIALS":'{"client_id":"fixture","client_secret":"fixture","refresh_token":"fixture"}'})
    @patch.object(generate, "request")
    def test_no_secret_receipt(self, request):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root/"state.json"
            output = io.StringIO()
            request.side_effect = [
                Response(b'{"access_token":"fixture"}'),Response(),
                Response(b'{"id":"unpublished-id","status":{"privacyStatus":"private"}}')]
            with patch.object(generate, "OUT", root), patch.object(generate, "STATE", ledger):
                generate.save(root/"metadata.json", {"id":"item","title":"private title","description":"fixture"})
                (root/"workflow_lab_short.mp4").write_bytes(b"fixture")
                generate.reserve()
                self.assertNotIn("private title",ledger.read_text())
                with contextlib.redirect_stdout(output):
                    generate.upload()
                self.assertNotIn("unpublished-id",ledger.read_text()+output.getvalue())
                self.assertEqual(json.loads(ledger.read_text())["item"]["privacy"],"private")
                self.assertRaises(RuntimeError,generate.reserve)
                self.assertRaises(RuntimeError,generate.upload)
                self.assertEqual(request.call_count,3)


if __name__ == "__main__":
    unittest.main()

