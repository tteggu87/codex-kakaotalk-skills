---
name: kakaotalk-export
description: Export a conversation from the Windows KakaoTalk PC app to a local text file. Use this whenever the user asks to save, export, back up, or automate "대화 내보내기" for an already-open KakaoTalk chat room, especially when the task should use a single Ctrl+S-based entry path from the visible desktop client.
---

# KakaoTalk Export

Use this skill for the simplest local Windows KakaoTalk export flow: keep the target chat window open, focus it, send `Ctrl+S`, then finish the Save As dialog.

## What this skill does

- Runs the bundled export script instead of re-deriving UI automation steps each time.
- Assumes the target KakaoTalk chat window is already open and visible.
- Uses one entry path only: activate the chat window, send `Ctrl+S`, then save the exported text file.

## Safety and scope

- Only use this for conversations the user already has access to in their own KakaoTalk desktop session.
- Do not use this skill to bypass permissions or extract chats from accounts the user does not control.
- Report clearly when the export trigger could not be opened automatically. Do not pretend the export succeeded.

## Inputs to collect

- `room title`: exact open chat window title if the user provides one. Default to `에이전트코리아` only when the user context already makes that room the obvious target.
- `output path`: if absent, let the script create a timestamped `.txt` file under the current workspace `exports/` directory.
- The KakaoTalk chat window must already be open before running the script.

## Command

Run the bundled script:

```powershell
python "$env:USERPROFILE\.codex\skills\kakaotalk-export\scripts\kakaotalk_export.py" --room-title "에이전트코리아" --overwrite
```

## Reporting

Always report:

- the saved file path
- that the run used the open-chat-window + `Ctrl+S` path
- file size if the save completed

If the script fails before saving, report the exact failing step and the next best action.
