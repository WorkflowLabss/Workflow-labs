# Connect Workflow Lab to YouTube

Use a desktop and a terminal with Python 3.10 or later. No Python packages are needed.
Download your existing **Desktop app** client JSON from [Google Auth Platform](https://console.cloud.google.com/auth/clients). Keep the download outside the checkout. Never send credentials or one-time codes in chat. Confirm that the YouTube Data API v3 is enabled for this project.

## Test one private Short

1. Put the MP4 and its matching JSON together on your own computer. For example, `sample.mp4` and `sample.json`. The JSON must have a title and description. An optional sha256 field binds the file to a specific render. Use general-audience content only.
2. Run `python tools/connect_youtube.py ~/Downloads/client.json --private ~/Videos/sample.mp4` with the actual paths. Use `python3` if needed.
3. Check the metadata and choose the Workflow Lab channel in Google's browser prompt. If the intended account is missing, cancel. The script requests only youtube.upload. It cannot inspect your channel list. No credentials are saved by this mode.
4. Verify processing, channel, sound, and **Private** visibility in [YouTube Studio](https://studio.youtube.com/). The local upload is independent of the repository queue. Never upload the same Short again through another workflow.

A reservation in `~/.workflow-lab/receipts` blocks automatic retries of identical bytes on this computer. Check Studio before clearing any unresolved reservation. No public or scheduled posting is enabled by this utility.

## Connect the existing draft workflow

Only after the private test, check the [Audience status](https://console.cloud.google.com/auth/audience). Google normally expires External Testing authorizations with upload scope after seven days. Follow Google's verification requirements for your app before relying on unattended access. A revoked authorization must be renewed.

Sign in with GitHub CLI using `gh auth login`. Review the repository's workflows and write access before making a secret available. Run `python tools/connect_youtube.py ~/Downloads/client.json --actions`. This asks before creating or replacing the repository secret `YOUTUBE_CREDENTIALS` on WorkflowLabss/Workflow-labs. It sends the three fields through the CLI's standard input. No file or token goes into Git.

The existing Build Video Draft action uses a separate script queue. Its manual upload checkbox sends a private draft from that queue, never a local MP4. Its scheduled runs only build drafts. A successful render alone does not confirm a YouTube upload.

## Verify locally

Run `python -m unittest discover -s tools -p 'test_connect_youtube.py'`. The tests mock Google and GitHub and do not upload anything.

[Google desktop authorization](https://developers.google.com/youtube/v3/guides/auth/installed-apps) · [Audience status](https://support.google.com/cloud/answer/15549945) · [YouTube resumable uploads](https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol)

