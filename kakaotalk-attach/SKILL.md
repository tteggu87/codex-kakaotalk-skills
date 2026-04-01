---
name: kakaotalk-attach
description: Attach and send a local file from the Windows KakaoTalk PC app into an already-open chat window. Use this whenever the user asks to upload, attach, send a document, or automate file sharing in a visible KakaoTalk desktop chat, especially when the workflow should stay inside the user's current desktop session without re-deriving UI steps.
---

# KakaoTalk Attach

Use this skill for the simplest local Windows KakaoTalk file-attachment flow: keep the target chat window open, click the file icon, choose the file, then confirm the KakaoTalk transfer popup.

## What this skill does

- Runs the bundled attachment script instead of re-deriving UI automation each time.
- Assumes the target KakaoTalk chat window is already open and visible.
- Uses one entry path only: activate the chat window, click the bottom file icon, fill the file chooser, then click the `파일 전송` popup's send button.

## Safety and scope

- Only use this for chats and files the user already has access to in their own KakaoTalk desktop session.
- Do not use this skill to bypass permissions, impersonate other users, or upload files into chats the user does not control.
- Report clearly when the file chooser or transfer popup did not complete. Do not pretend the upload succeeded.

## Inputs to collect

- `room title`: exact open chat window title if the user provides one. Default to a room only when the current thread already makes that room the obvious target.
- `file path`: exact path to the local file to attach.
- The KakaoTalk chat window must already be open before running the script.

## Command

Run the bundled script:

```powershell
python "$env:USERPROFILE\.codex\skills\kakaotalk-attach\scripts\kakaotalk_attach.py" --room-title "황성환" --file "C:\python_Github\playground\attach_test_9.txt"
```

Use `--dry-run` when the user wants a safe preflight that only resolves the window and file path:

```powershell
python "$env:USERPROFILE\.codex\skills\kakaotalk-attach\scripts\kakaotalk_attach.py" --room-title "황성환" --file "C:\python_Github\playground\attach_test_9.txt" --dry-run
```

## Reporting

Always report:

- the file path that was targeted
- that the run used the open-chat-window + file-icon path
- whether the `파일 전송` popup was completed

If the script fails before the upload finishes, report the exact failing step and the next best action.
