# Codex KakaoTalk Skills

Public copy of two Windows Codex skills for automating KakaoTalk desktop workflows:

- `kakaotalk-export`: export an already-open chat room to a local `.txt` file
- `kakaotalk-attach`: attach and send a local file into an already-open chat room

## Included Skills

- [kakaotalk-export](./kakaotalk-export/SKILL.md)
- [kakaotalk-attach](./kakaotalk-attach/SKILL.md)

## Requirements

- Windows with KakaoTalk PC installed and logged in
- Python 3.10+
- The chat window must already be open before running either script

Install Python dependencies:

```powershell
pip install -r requirements.txt
```

## Notes

- These skills automate the user's own local KakaoTalk desktop session.
- They are intended only for chats and files the user already has access to.
- The bundled `SKILL.md` files assume the skills are installed under `$env:USERPROFILE\.codex\skills\...`.
