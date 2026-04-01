#!/usr/bin/env python
"""
Attach a file to an already-open KakaoTalk chat window.

Minimal-complexity contract:
- The target chat window is already open.
- The script clicks the chat window's file icon to open the file chooser.
- The script fills the file path and confirms the dialog.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

import win32con

from kakaotalk_ui import (
    OPEN_DIALOG_TITLE_KEYWORDS,
    activate_window,
    click_transfer_popup_send_button,
    close_window,
    ensure_existing_file,
    find_chat_window,
    find_dialog,
    focus_chat_input,
    press_combo,
    press_key,
    set_dialog_filename,
    wait_for_ephemeral_kakao_popup,
    wait_for_dialog,
    wait_for_window_closed,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Attach a file to a KakaoTalk chat")
    parser.add_argument("--room-title", default="에이전트코리아", help="Exact open chat window title.")
    parser.add_argument("--file", required=True, help="Absolute or relative path to the file to attach.")
    parser.add_argument("--timeout", type=float, default=8.0, help="Seconds to wait for the Open dialog.")
    parser.add_argument("--dry-run", action="store_true", help="Resolve the target and stop before attaching.")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="Console log level.",
    )
    return parser.parse_args()


def setup_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level), format="[%(levelname)s] %(message)s")


def main() -> int:
    args = parse_args()
    setup_logging(args.log_level)

    if sys.platform != "win32":
        raise RuntimeError("This script only runs on Windows.")

    file_path = ensure_existing_file(args.file)
    chat_window = find_chat_window(args.room_title)
    if chat_window is None:
        raise RuntimeError(f"Open chat window not found: {args.room_title!r}")

    activate_window(chat_window.hwnd)
    focus_chat_input(chat_window.hwnd)
    logging.info("Using the chat shortcut-first attachment flow.")

    if args.dry_run:
        print(f"dry_run_room={args.room_title}")
        print(f"dry_run_file={file_path}")
        return 0

    existing = find_dialog(OPEN_DIALOG_TITLE_KEYWORDS, chat_window.pid)
    if existing is None:
        press_combo(win32con.VK_CONTROL, ord("T"))
        dialog = wait_for_dialog(OPEN_DIALOG_TITLE_KEYWORDS, chat_window.pid, args.timeout)
    else:
        dialog = existing

    if dialog is None:
        raise RuntimeError("Ctrl+T did not open the file chooser dialog.")

    set_dialog_filename(dialog.hwnd, str(file_path))
    time.sleep(0.4)
    activate_window(dialog.hwnd)
    press_key(win32con.VK_RETURN)

    popup = wait_for_ephemeral_kakao_popup(
        preferred_pid=chat_window.pid,
        exclude_hwnds=(chat_window.hwnd,),
        timeout=args.timeout,
    )
    if popup is not None:
        time.sleep(0.2)
        click_transfer_popup_send_button(popup.hwnd)
        if not wait_for_window_closed(popup.hwnd, 1.5):
            click_transfer_popup_send_button(popup.hwnd)
            if not wait_for_window_closed(popup.hwnd, 3.0):
                raise RuntimeError("The KakaoTalk file-transfer popup did not close after confirmation.")
        close_window(dialog.hwnd)
    elif not wait_for_window_closed(dialog.hwnd, args.timeout):
        raise RuntimeError("The file chooser did not close and no KakaoTalk file-transfer popup appeared.")

    print(f"attached_file={file_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        logging.error("%s", exc)
        raise SystemExit(1)
