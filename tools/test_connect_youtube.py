import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import connect_youtube as app


class TestConnect(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.video = self.root/"test.mp4"
        self.video.write_bytes(b"fixture")
        self.meta = dict(title="Test", description="Demo", privacyStatus="public")
        self.client = dict(client_id="fixture",client_secret="dummy",unused="never store")

    @patch.object(app, "send")
    def test_only_private_and_at_most_once(self, send):
        send.side_effect = [({"Location":"https://www.googleapis.com/upload/test"},b""),
                            ({},b'{"id":"abc","status":{"privacyStatus":"private"}}')]
        app.private_upload(self.video,self.meta,"dummy",self.root)
        p = json.loads(send.call_args_list[0].args[1])
        self.assertEqual(p["status"]["privacyStatus"],"private")
        self.assertIn("notifySubscribers=false",send.call_args_list[0].args[0])
        self.assertRaises(app.Stop,app.private_upload,self.video,self.meta,"dummy",self.root)
        self.assertEqual(send.call_count,2)

    @patch.object(app, "send")
    def test_unexpected_host(self, send):
        send.return_value=({"Location":"https://www.googleapis.com.example.com/no"},b"")
        self.assertRaises(app.Stop,app.private_upload,self.video,self.meta,"dummy",self.root)
        self.assertEqual(send.call_count,1)

    @patch.object(app, "send")
    def test_missing_privacy_or_uncertain_result_blocks_retry(self, send):
        send.side_effect=[({"Location":"https://www.googleapis.com/test"},b""),
                          ({},b'{"id":"test","status":{}}')]
        self.assertRaises(app.Stop,app.private_upload,self.video,self.meta,"dummy",self.root)
        self.assertRaises(app.Stop,app.private_upload,self.video,self.meta,"dummy",self.root)
        self.assertEqual(send.call_count,2)

    @patch.object(app.subprocess, "run")
    def test_secret_stdin_only(self, run):
        app.configure("gh",self.client,dict(refresh_token="refresh-fixture"))
        self.assertNotIn("refresh-fixture",str(run.call_args.args))
        self.assertEqual(set(json.loads(run.call_args.kwargs["input"])),
                         {"client_id","client_secret","refresh_token"})

    @patch.object(app.subprocess, "run")
    def test_reject_missing_refresh(self, run):
        self.assertRaises(app.Stop,app.configure,"gh",self.client,{})
        run.assert_not_called()

    def test_metadata_guard(self):
        self.assertRaises(app.Stop,app.payload,dict(title="x",description="<bad>"))


if __name__ == "__main__":
    unittest.main()

