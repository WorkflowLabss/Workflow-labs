"""Authorize Workflow Lab via a local, single-use Google Desktop OAuth flow.
Python 3.10+. No credentials are printed or stored on disk. No public mode.
"""
import argparse
import base64
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = "WorkflowLabss/Workflow-labs"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = ("https://www.googleapis.com/upload/youtube/v3/videos?"
          "uploadType=resumable&part=snippet,status&notifySubscribers=false")
SECRET = "YOUTUBE_CREDENTIALS"


class Stop(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def send(url, data, headers, method="POST"):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {
        "oauth2.googleapis.com", "www.googleapis.com", "youtube.googleapis.com"
    }:
        raise Stop("Unexpected API destination. No request sent.")
    req = urllib.request.Request(url, data, headers, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=180) as res:
        return res.headers, res.read()


def auth(client, save):
    # The callback is one use only. Never log the URL or the returned code.
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path)
            items = urllib.parse.parse_qs(path.query)
            if (path.path != "/" or self.headers.get("Host") != host
                    or items.get("state") != [state]):
                self.send_error(400)
                return
            result["code"] = items.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/plain")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"Return to Workflow Lab in your terminal to check the result.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        host = "127.0.0.1:" + str(server.server_port)
        uri = "http://" + host + "/"
        params = dict(client_id=client["client_id"], redirect_uri=uri,
                      response_type="code", scope=SCOPE, state=state,
                      code_challenge=challenge, code_challenge_method="S256",
                      access_type="offline" if save else "online",
                      prompt="select_account consent")
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
        print("In your browser, choose the intended Workflow Lab channel. Cancel if it is missing.")
        if not webbrowser.open(url):
            raise Stop("Use a desktop terminal on the same computer as your browser.")
        end = time.monotonic() + 240
        while not result and time.monotonic() < end:
            server.handle_request()
    if not result.get("code"):
        raise Stop("Google authorization was cancelled or timed out.")
    params = dict(client_id=client["client_id"], client_secret=client["client_secret"],
                  redirect_uri=uri, grant_type="authorization_code",
                  code=result["code"], code_verifier=verifier)
    _, raw = send(TOKEN, urllib.parse.urlencode(params).encode(),
                  {"Content-Type": "application/x-www-form-urlencoded"})
    res = json.loads(raw)
    if SCOPE not in res.get("scope", SCOPE).split() or not res.get("access_token"):
        raise Stop("The upload permission was not granted.")
    return res


def payload(meta):
    title = meta["title"].strip()
    desc = meta["description"].strip()
    if not 0 < len(title) <= 100 or len(desc.encode()) > 5000 or any(ch in title+desc for ch in "<>"):
        raise Stop("Check title and description length and remove angle brackets.")
    return {"snippet": {"title": title, "description": desc, "categoryId": "27",
                        "defaultLanguage": "en"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}


def private_upload(video, info, access, receipts):
    # An atomic local reservation precedes the upload session. Keep it on uncertain failures.
    data = video.read_bytes()
    key = hashlib.sha256(data).hexdigest()
    receipts.mkdir(parents=True, mode=0o700, exist_ok=True)
    record = receipts / (key+".json")
    try:
        with record.open("x") as file:
            json.dump({"status": "reserved"}, file)
    except FileExistsError:
        raise Stop("Already reserved or uploaded on this computer. Reconcile in Studio.")
    headers = {"Authorization": "Bearer "+access, "Content-Type": "application/json",
               "X-Upload-Content-Length": str(len(data)), "X-Upload-Content-Type": "video/mp4"}
    head, _ = send(UPLOAD, json.dumps(payload(info)).encode(), headers)
    session = head["Location"]
    p = urllib.parse.urlsplit(session)
    if p.scheme != "https" or p.netloc not in {"www.googleapis.com", "youtube.googleapis.com"}:
        raise Stop("Unexpected session host. Check YouTube Studio.")
    _, raw = send(session, data, {"Authorization": "Bearer "+access,
                                  "Content-Type": "video/mp4"}, "PUT")
    obj = json.loads(raw)
    if not obj.get("id") or obj.get("status", {}).get("privacyStatus") != "private":
        raise Stop("No verified private receipt. Inspect YouTube Studio now.")
    record.write_text(json.dumps({"status": "private", "video_id": obj["id"]}))
    print("YouTube accepted the private upload. Check channel, processing and privacy in Studio.")


def configure(gh, client, token):
    if not token.get("refresh_token"):
        raise Stop("No refresh token. The Actions secret was not changed.")
    cfg = {key: client[key] for key in ("client_id", "client_secret")}
    cfg["refresh_token"] = token["refresh_token"]
    # Never include credential values in command arguments, shell history or logs.
    subprocess.run([gh, "secret", "set", SECRET, "--repo", REPO],
                   input=json.dumps(cfg).encode(), check=True, capture_output=True)
    print("GitHub accepted the encrypted secret. Public posting remains off.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path, help="Desktop OAuth JSON outside this checkout")
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--private", type=Path, help="Approved MP4 with same-stem JSON beside it")
    options.add_argument("--actions", action="store_true", help="Set the Actions secret using gh")
    args = parser.parse_args()
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        raise Stop("This is a local desktop utility.")
    client = json.loads(args.client.expanduser().read_text(encoding="utf-8")).get("installed", {})
    if not all(client.get(k) for k in ("client_id", "client_secret")):
        raise Stop("Choose the Desktop application client download.")
    if args.actions:
        gh = shutil.which("gh")
        if not gh:
            raise Stop("GitHub CLI is required for --actions. Run gh auth login first.")
        subprocess.run([gh,"secret","list","--repo",REPO],check=True,capture_output=True)
        print("This sets or replaces", SECRET, "in", REPO)
        print("For long-running use, first verify Google Audience status. External Testing tokens expire.")
        if input("Type SET to authorize this change: ") != "SET":
            return
        configure(gh, client, auth(client, True))
    else:
        video = args.private.expanduser()
        if video.suffix.lower() != ".mp4" or not 0 < video.stat().st_size <= 150*1024**2:
            raise Stop("Select a nonempty MP4 no larger than 150 MiB.")
        meta = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
        payload(meta)
        if meta.get("sha256") and meta["sha256"] != hashlib.sha256(video.read_bytes()).hexdigest():
            raise Stop("Video differs from reviewed metadata.")
        print("One PRIVATE upload for a general audience. No subscriber notification.")
        print(json.dumps(payload(meta)["snippet"], ensure_ascii=False, indent=2))
        if input("Type PRIVATE to authorize the upload: ") != "PRIVATE":
            return
        private_upload(video, meta, auth(client, False)["access_token"],
                       Path.home()/".workflow-lab"/"receipts")


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        sys.exit(str(e))
    except urllib.error.HTTPError as e:
        sys.exit(f"Google returned HTTP {e.code}. Inspect authorization and Studio before retrying.")
    except (Exception, KeyboardInterrupt):
        sys.exit("Stopped. Check input files, browser and account access. Check Studio before retrying.")

