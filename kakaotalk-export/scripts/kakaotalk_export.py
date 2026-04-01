#!/usr/bin/env python
"""
Automate KakaoTalk chat export on Windows.

This version deliberately keeps a single entry path:

1. The target KakaoTalk chat window is already open.
2. The script activates that window.
3. The script sends Ctrl+S.
4. The script completes the Save As dialog.

If Ctrl+S does not open the export dialog in the current KakaoTalk UI state,
the script stops with a direct error instead of trying multiple UI branches.
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import uiautomation as auto
from PIL import ImageGrab
import win32api
import win32clipboard
import win32con
import win32gui
import win32process


USER32 = ctypes.windll.user32
SAVE_DIALOG_TITLE_KEYWORDS = ("다른 이름으로 저장", "저장")
EXPORT_COMPLETE_TITLES = ("대화 내보내기", "내보내기")
EXPORT_COMPLETE_TEXTS = ("완료되었습니다.", "100%")
STEP_CAPTURE_DIR: Path | None = None
STEP_CAPTURE_INDEX = 0


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    rect: tuple[int, int, int, int]
    pid: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a KakaoTalk chat room")
    parser.add_argument(
        "--room-title",
        default="에이전트코리아",
        help="Exact title of the open KakaoTalk chat window.",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Output .txt path. Defaults to ./exports/<room>_<timestamp>.txt",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=8.0,
        help="Seconds to wait for the export Save As dialog.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Delete an existing output file before saving.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="Console log level.",
    )
    parser.add_argument(
        "--capture-dir",
        default="",
        help="Optional directory for full-screen step screenshots.",
    )
    return parser.parse_args()


def setup_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level), format="[%(levelname)s] %(message)s")


def configure_capture_dir(capture_dir: str) -> None:
    global STEP_CAPTURE_DIR, STEP_CAPTURE_INDEX
    STEP_CAPTURE_INDEX = 0
    if not capture_dir:
        STEP_CAPTURE_DIR = None
        return
    STEP_CAPTURE_DIR = Path(capture_dir).expanduser().resolve()
    STEP_CAPTURE_DIR.mkdir(parents=True, exist_ok=True)


def capture_step(label: str) -> None:
    global STEP_CAPTURE_INDEX
    if STEP_CAPTURE_DIR is None:
        return
    STEP_CAPTURE_INDEX += 1
    safe_label = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in label).strip("_") or "step"
    output_path = STEP_CAPTURE_DIR / f"{STEP_CAPTURE_INDEX:02d}_{safe_label}.png"
    try:
        ImageGrab.grab(all_screens=True).save(output_path)
        logging.info("Captured full screen: %s", output_path)
    except Exception as exc:
        logging.warning("Full-screen capture failed at %s: %s", label, exc)


def iter_top_windows() -> Iterable[WindowInfo]:
    windows: list[WindowInfo] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        if not win32gui.IsWindow(hwnd):
            return True
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        class_name = win32gui.GetClassName(hwnd)
        rect = win32gui.GetWindowRect(hwnd)
        _thread_id, pid = win32process.GetWindowThreadProcessId(hwnd)
        windows.append(WindowInfo(hwnd=hwnd, title=title, class_name=class_name, rect=rect, pid=pid))
        return True

    win32gui.EnumWindows(callback, 0)
    return windows


def find_chat_window(room_title: str) -> WindowInfo | None:
    for win in iter_top_windows():
        if win.class_name == "EVA_Window_Dblclk" and win.title == room_title:
            return win
    return None


def find_chat_window_by_pid(preferred_pid: int | None) -> WindowInfo | None:
    for win in iter_top_windows():
        if win.class_name == "EVA_Window_Dblclk" and (preferred_pid is None or win.pid == preferred_pid):
            return win
    return None


def find_save_dialog(preferred_pid: int | None = None) -> WindowInfo | None:
    candidates: list[WindowInfo] = []
    for win in iter_top_windows():
        if win.class_name != "#32770":
            continue
        if not any(keyword in win.title for keyword in SAVE_DIALOG_TITLE_KEYWORDS):
            continue
        candidates.append(win)
    if not candidates:
        return None
    if preferred_pid is not None:
        for candidate in candidates:
            if candidate.pid == preferred_pid:
                return candidate
    return candidates[0]


def wait_for_save_dialog(preferred_pid: int | None, timeout: float) -> WindowInfo | None:
    end_time = time.time() + timeout
    while time.time() < end_time:
        dialog = find_save_dialog(preferred_pid)
        if dialog is not None:
            return dialog
        time.sleep(0.25)
    return None


def activate_window(hwnd: int) -> None:
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    else:
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    USER32.BringWindowToTop(hwnd)
    USER32.SetForegroundWindow(hwnd)
    time.sleep(0.2)


def click_screen_point(x: int, y: int, button: str = "left") -> None:
    win32api.SetCursorPos((x, y))
    time.sleep(0.05)
    if button == "left":
        down = win32con.MOUSEEVENTF_LEFTDOWN
        up = win32con.MOUSEEVENTF_LEFTUP
    else:
        down = win32con.MOUSEEVENTF_RIGHTDOWN
        up = win32con.MOUSEEVENTF_RIGHTUP
    win32api.mouse_event(down, 0, 0, 0, 0)
    time.sleep(0.03)
    win32api.mouse_event(up, 0, 0, 0, 0)


def press_key(virtual_key: int) -> None:
    win32api.keybd_event(virtual_key, 0, 0, 0)
    time.sleep(0.03)
    win32api.keybd_event(virtual_key, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)


def press_combo(*virtual_keys: int) -> None:
    for vk in virtual_keys:
        win32api.keybd_event(vk, 0, 0, 0)
        time.sleep(0.03)
    for vk in reversed(virtual_keys):
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)


def open_export_dialog(room_title: str, timeout: float) -> WindowInfo:
    chat_window = find_chat_window(room_title)
    if chat_window is None:
        raise RuntimeError(
            f"Open chat window not found: {room_title!r}. "
            "Keep the target KakaoTalk chat window open and rerun."
        )

    if dismiss_export_complete_popup(chat_window.pid, timeout=1.0):
        logging.info("Dismissed an existing export completion popup before Ctrl+S.")
        capture_step("preexisting_export_popup_dismissed")
        time.sleep(0.3)

    existing = find_save_dialog(chat_window.pid)
    if existing is not None:
        logging.info("Detected existing Save As dialog.")
        return existing

    activate_window(chat_window.hwnd)
    left, top, right, bottom = chat_window.rect
    width = right - left
    height = bottom - top
    focus_point = (
        left + min(180, max(120, width // 4)),
        bottom - min(55, max(40, height // 14)),
    )
    click_screen_point(*focus_point)
    capture_step("chat_window_ready")
    time.sleep(0.15)
    logging.debug("Trying Ctrl+S from focused chat area at (%s, %s)", *focus_point)
    press_combo(win32con.VK_CONTROL, ord("S"))
    dialog = wait_for_save_dialog(chat_window.pid, timeout)
    if dialog is not None:
        capture_step("save_dialog_opened")
        return dialog

    raise RuntimeError(
        "Ctrl+S did not open the export Save As dialog. "
        "Keep the target chat window in front and verify that the KakaoTalk chat "
        "window itself is focused before rerunning."
    )


def ensure_output_path(args: argparse.Namespace) -> Path:
    if args.output:
        path = Path(args.output).expanduser()
    else:
        safe_room = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in args.room_title).strip("_")
        if not safe_room:
            safe_room = "kakaotalk_export"
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        path = Path.cwd() / "exports" / f"{safe_room}_{timestamp}.txt"
    if path.suffix.lower() != ".txt":
        path = path.with_suffix(".txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if not args.overwrite:
            raise RuntimeError(f"Output already exists: {path}. Re-run with --overwrite or choose another path.")
        path.unlink()
    return path.resolve()


def copy_to_clipboard(text: str) -> None:
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def set_text_via_ui(edit_control: auto.Control, text: str) -> None:
    try:
        edit_control.GetValuePattern().SetValue(text)
        return
    except Exception:
        pass
    try:
        edit_control.GetLegacyIAccessiblePattern().SetValue(text)
        return
    except Exception:
        pass

    edit_control.Click()
    time.sleep(0.1)
    copy_to_clipboard(text)
    press_combo(win32con.VK_CONTROL, ord("A"))
    time.sleep(0.05)
    press_combo(win32con.VK_CONTROL, ord("V"))


def click_button(button: auto.Control) -> None:
    try:
        button.GetInvokePattern().Invoke()
        return
    except Exception:
        pass
    button.Click()


def click_button_center(button: auto.Control) -> None:
    rect = button.BoundingRectangle
    if rect:
        click_screen_point((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)


def close_window(hwnd: int) -> None:
    if win32gui.IsWindow(hwnd):
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


def wait_until_window_closed(hwnd: int, timeout: float) -> bool:
    end_time = time.time() + timeout
    while time.time() < end_time:
        if not win32gui.IsWindow(hwnd):
            return True
        if not win32gui.IsWindowVisible(hwnd):
            return True
        time.sleep(0.1)
    return False


def find_yellow_confirm_button_point(rect: tuple[int, int, int, int]) -> tuple[int, int] | None:
    left, top, right, bottom = rect
    image = ImageGrab.grab(all_screens=True).convert("RGB")
    candidates: list[tuple[int, int, int, int, int]] = []

    for y in range(max(0, top), min(image.height, bottom)):
        run_start = None
        for x in range(max(0, left), min(image.width, right)):
            r, g, b = image.getpixel((x, y))
            is_yellow = r > 220 and g > 180 and b < 90
            if is_yellow and run_start is None:
                run_start = x
            elif not is_yellow and run_start is not None:
                run_width = x - run_start
                if 40 <= run_width <= 180:
                    candidates.append((run_start, y, x - 1, y, run_width))
                run_start = None
        if run_start is not None:
            run_width = min(image.width, right) - run_start
            if 40 <= run_width <= 180:
                candidates.append((run_start, y, min(image.width, right) - 1, y, run_width))

    if not candidates:
        return None

    best = max(candidates, key=lambda item: (item[1], item[4]))
    x1, y1, x2, _, _ = best
    return ((x1 + x2) // 2, y1)


def find_export_complete_popup(preferred_pid: int | None, exclude_hwnds: tuple[int, ...] = ()) -> WindowInfo | None:
    excluded = set(exclude_hwnds)
    for win in iter_top_windows():
        if win.hwnd in excluded:
            continue
        if preferred_pid is not None and win.pid != preferred_pid:
            continue
        control = auto.ControlFromHandle(win.hwnd)
        has_completion_text = any(control.TextControl(Name=text).Exists(maxSearchSeconds=0.2) for text in EXPORT_COMPLETE_TEXTS)
        has_confirm_button = control.ButtonControl(Name="확인").Exists(maxSearchSeconds=0.2)
        has_expected_title = any(token in win.title for token in EXPORT_COMPLETE_TITLES)
        if (has_completion_text and has_confirm_button) or (has_expected_title and has_confirm_button):
            return win
        width = win.rect[2] - win.rect[0]
        height = win.rect[3] - win.rect[1]
        if win.class_name == "EVA_Window_Dblclk" and not win.title and 320 <= width <= 520 and 220 <= height <= 420:
            return win
    return None


def find_inline_export_complete_host(preferred_pid: int | None, exclude_hwnds: tuple[int, ...] = ()) -> WindowInfo | None:
    excluded = set(exclude_hwnds)
    for win in iter_top_windows():
        if win.hwnd in excluded:
            continue
        if preferred_pid is not None and win.pid != preferred_pid:
            continue
        if win.class_name != "EVA_Window_Dblclk":
            continue
        control = auto.ControlFromHandle(win.hwnd)
        has_completion_text = any(
            control.TextControl(Name=text).Exists(maxSearchSeconds=0.2) for text in EXPORT_COMPLETE_TEXTS
        )
        has_confirm_button = control.ButtonControl(Name="확인").Exists(maxSearchSeconds=0.2)
        if has_completion_text and has_confirm_button:
            return win
    return None


def wait_for_export_complete_popup(preferred_pid: int | None, timeout: float, exclude_hwnds: tuple[int, ...] = ()) -> WindowInfo | None:
    end_time = time.time() + timeout
    while time.time() < end_time:
        popup = find_export_complete_popup(preferred_pid, exclude_hwnds=exclude_hwnds)
        if popup is not None:
            return popup
        time.sleep(0.2)
    return None


def dismiss_export_complete_popup(
    preferred_pid: int | None,
    timeout: float,
    exclude_hwnds: tuple[int, ...] = (),
    guarded_enter_delay: float = 0.0,
) -> bool:
    popup = wait_for_export_complete_popup(preferred_pid, timeout, exclude_hwnds=exclude_hwnds)
    if popup is None:
        popup = find_inline_export_complete_host(preferred_pid, exclude_hwnds=exclude_hwnds)
        if popup is None:
            capture_step("export_popup_not_found")
            return False

    control = auto.ControlFromHandle(popup.hwnd)
    button = control.ButtonControl(Name="확인")
    activate_window(popup.hwnd)
    capture_step("export_popup_found")
    if guarded_enter_delay > 0:
        logging.info("Waiting %.1f seconds before confirming the export completion popup.", guarded_enter_delay)
        time.sleep(guarded_enter_delay)
        capture_step("export_popup_guard_wait_finished")
        if wait_until_window_closed(popup.hwnd, timeout=0.0):
            capture_step("export_popup_closed")
            return True
        logging.info("Reactivating the export completion popup after the wait.")
        capture_step("export_popup_reactivation_attempted")
        activate_window(popup.hwnd)
        press_key(win32con.VK_RETURN)
        capture_step("export_popup_enter_attempted")
        if wait_until_window_closed(popup.hwnd, 4.0):
            capture_step("export_popup_closed")
            return True
        close_window(popup.hwnd)
        capture_step("export_popup_close_requested")
        if wait_until_window_closed(popup.hwnd, 2.0):
            capture_step("export_popup_closed")
            return True

    left, top, right, bottom = popup.rect
    body_click_point = (left + ((right - left) // 2), top + min(int((bottom - top) * 0.45), max(90, (bottom - top) // 2)))
    confirm_guess_point = (left + int((right - left) * 0.72), top + int((bottom - top) * 0.82))
    yellow_point = find_yellow_confirm_button_point(popup.rect)
    if yellow_point is not None:
        click_screen_point(*yellow_point)
        capture_step("export_popup_confirm_attempted")
        if wait_until_window_closed(popup.hwnd, 4.0):
            capture_step("export_popup_closed")
            return True
    for text in EXPORT_COMPLETE_TEXTS:
        completion_text = control.TextControl(Name=text)
        if completion_text.Exists(maxSearchSeconds=0.2):
            rect = completion_text.BoundingRectangle
            if rect:
                body_click_point = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
                break
    else:
        if button.Exists(maxSearchSeconds=0.2):
            rect = button.BoundingRectangle
            if rect:
                body_click_point = ((rect.left + rect.right) // 2, max(top + 80, rect.top - 80))
    click_screen_point(*body_click_point)
    time.sleep(1.0)
    capture_step("export_popup_body_clicked")
    if button.Exists(maxSearchSeconds=0.5):
        try:
            click_button(button)
        except Exception:
            click_button_center(button)
    else:
        if yellow_point is not None:
            click_screen_point(*yellow_point)
        else:
            click_screen_point(*confirm_guess_point)
    capture_step("export_popup_confirm_attempted")
    if wait_until_window_closed(popup.hwnd, 4.0):
        capture_step("export_popup_closed")
        return True
    close_window(popup.hwnd)
    capture_step("export_popup_close_requested")
    if wait_until_window_closed(popup.hwnd, 2.0):
        capture_step("export_popup_closed")
        return True
    if button.Exists(maxSearchSeconds=0.2):
        click_button_center(button)
    else:
        yellow_point = find_yellow_confirm_button_point(popup.rect)
        if yellow_point is not None:
            click_screen_point(*yellow_point)
        else:
            click_screen_point(*confirm_guess_point)
        capture_step("export_popup_second_click")
        closed = wait_until_window_closed(popup.hwnd, 4.0)
        capture_step("export_popup_closed" if closed else "export_popup_close_failed")
        return closed
    press_key(win32con.VK_RETURN)
    capture_step("export_popup_enter_fallback")
    closed = wait_until_window_closed(popup.hwnd, 4.0)
    if not closed:
        close_window(popup.hwnd)
        capture_step("export_popup_close_requested")
        closed = wait_until_window_closed(popup.hwnd, 2.0)
    capture_step("export_popup_closed" if closed else "export_popup_close_failed")
    return closed


def complete_save_dialog(dialog: WindowInfo, output_path: Path, timeout: float) -> None:
    logging.info("Filling Save As dialog: %s", output_path)
    dialog_control = auto.ControlFromHandle(dialog.hwnd)
    edit = dialog_control.EditControl(AutomationId="1001")
    if not edit.Exists(maxSearchSeconds=1):
        edit = dialog_control.EditControl(foundIndex=1)
    if not edit.Exists(maxSearchSeconds=1):
        raise RuntimeError("Could not find the filename input in the Save As dialog.")

    save_button = dialog_control.ButtonControl(AutomationId="1")
    if not save_button.Exists(maxSearchSeconds=1):
        save_button = dialog_control.ButtonControl(Name="저장(S)")
    if not save_button.Exists(maxSearchSeconds=1):
        raise RuntimeError("Could not find the Save button in the Save As dialog.")

    activate_window(dialog.hwnd)
    set_text_via_ui(edit, str(output_path))
    time.sleep(0.2)
    capture_step("save_dialog_filled")
    click_button(save_button)
    capture_step("save_clicked")

    end_time = time.time() + timeout
    while time.time() < end_time:
        if output_path.exists():
            capture_step("export_file_created")
            if not dismiss_export_complete_popup(
                dialog.pid,
                timeout=max(timeout, 12.0),
                exclude_hwnds=(dialog.hwnd,),
                guarded_enter_delay=10.0,
            ):
                raise RuntimeError(
                    "The export file was created, but the export completion popup "
                    "was not confirmed and closed."
                )
            return
        time.sleep(0.25)
    raise RuntimeError(f"Save dialog completed, but output file was not created: {output_path}")


def main() -> int:
    args = parse_args()
    setup_logging(args.log_level)
    configure_capture_dir(args.capture_dir)

    if sys.platform != "win32":
        raise RuntimeError("This script only runs on Windows.")

    output_path = ensure_output_path(args)
    logging.info("Target output: %s", output_path)
    dialog = open_export_dialog(args.room_title, args.timeout)

    complete_save_dialog(dialog, output_path, timeout=args.timeout)

    file_size = output_path.stat().st_size
    print(f"saved_path={output_path}")
    print(f"saved_bytes={file_size}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        capture_step("export_error")
        logging.error("%s", exc)
        raise SystemExit(1)
