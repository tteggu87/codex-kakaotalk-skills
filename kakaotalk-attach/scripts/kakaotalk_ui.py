from __future__ import annotations

import ctypes
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import uiautomation as auto
import win32api
import win32clipboard
import win32con
import win32gui
import win32process


USER32 = ctypes.windll.user32
SAVE_DIALOG_TITLE_KEYWORDS = ("다른 이름으로 저장", "저장")
OPEN_DIALOG_TITLE_KEYWORDS = ("열기", "Open", "파일 업로드")


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    rect: tuple[int, int, int, int]
    pid: int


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


def find_dialog(title_keywords: Sequence[str], preferred_pid: int | None = None) -> WindowInfo | None:
    candidates: list[WindowInfo] = []
    for win in iter_top_windows():
        if win.class_name != "#32770":
            continue
        if not any(keyword in win.title for keyword in title_keywords):
            continue
        candidates.append(win)
    if not candidates:
        return None
    if preferred_pid is not None:
        for candidate in candidates:
            if candidate.pid == preferred_pid:
                return candidate
    return candidates[0]


def wait_for_dialog(
    title_keywords: Sequence[str],
    preferred_pid: int | None,
    timeout: float,
) -> WindowInfo | None:
    end_time = time.time() + timeout
    while time.time() < end_time:
        dialog = find_dialog(title_keywords, preferred_pid)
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


def click_rect_center(rect: tuple[int, int, int, int]) -> None:
    left, top, right, bottom = rect
    click_screen_point((left + right) // 2, (top + bottom) // 2)


def post_left_click(hwnd: int, client_x: int, client_y: int) -> None:
    lparam = win32api.MAKELONG(client_x, client_y)
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
    time.sleep(0.03)
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, lparam)


def click_chat_attach_icon(chat_hwnd: int) -> None:
    _left, _top, right, bottom = win32gui.GetClientRect(chat_hwnd)
    width = right
    height = bottom
    # The paper/file icon lives on the bottom toolbar, slightly right of the smile icon.
    client_x = int(width * 0.184)
    client_y = int(height * 0.967)
    post_left_click(chat_hwnd, client_x, client_y)


def click_transfer_popup_send_button(popup_hwnd: int) -> None:
    _left, _top, right, bottom = win32gui.GetClientRect(popup_hwnd)
    client_x = right // 2
    client_y = int(bottom * 0.79)
    post_left_click(popup_hwnd, client_x, client_y)


def close_window(hwnd: int) -> None:
    if win32gui.IsWindow(hwnd):
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


def press_combo(*virtual_keys: int) -> None:
    for vk in virtual_keys:
        win32api.keybd_event(vk, 0, 0, 0)
        time.sleep(0.03)
    for vk in reversed(virtual_keys):
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)


def press_key(virtual_key: int) -> None:
    win32api.keybd_event(virtual_key, 0, 0, 0)
    time.sleep(0.03)
    win32api.keybd_event(virtual_key, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)


def list_child_windows(parent: int) -> list[tuple[int, str, tuple[int, int, int, int]]]:
    children: list[tuple[int, str, tuple[int, int, int, int]]] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        children.append((hwnd, win32gui.GetClassName(hwnd), win32gui.GetWindowRect(hwnd)))
        return True

    win32gui.EnumChildWindows(parent, callback, 0)
    return children


def find_bottom_rich_edit(parent: int) -> int | None:
    candidates = [item for item in list_child_windows(parent) if item[1] == "RICHEDIT50W"]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[2][1], item[2][0]))
    return candidates[-1][0]


def focus_chat_input(chat_hwnd: int) -> int | None:
    edit_hwnd = find_bottom_rich_edit(chat_hwnd)
    if edit_hwnd is not None and win32gui.IsWindow(edit_hwnd):
        click_rect_center(win32gui.GetWindowRect(edit_hwnd))
        time.sleep(0.1)
        return edit_hwnd

    left, top, right, bottom = win32gui.GetWindowRect(chat_hwnd)
    fallback_rect = (left + 40, bottom - 140, right - 40, bottom - 40)
    click_rect_center(fallback_rect)
    time.sleep(0.1)
    return None


def copy_to_clipboard(text: str) -> None:
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def replace_focused_text(text: str) -> None:
    copy_to_clipboard(text)
    press_combo(win32con.VK_CONTROL, ord("A"))
    press_key(win32con.VK_DELETE)
    press_combo(win32con.VK_CONTROL, ord("V"))
    time.sleep(0.1)


def set_dialog_filename(dialog_hwnd: int, value: str) -> None:
    dialog = auto.ControlFromHandle(dialog_hwnd)
    edit = dialog.EditControl(AutomationId="1148")
    if not edit.Exists(maxSearchSeconds=0.5):
        edit = dialog.EditControl(AutomationId="1001")
    if not edit.Exists(maxSearchSeconds=0.5):
        edit = dialog.EditControl(foundIndex=1)
    if not edit.Exists(maxSearchSeconds=0.5):
        raise RuntimeError("Could not find the file-name input in the dialog.")

    try:
        edit.GetValuePattern().SetValue(value)
    except Exception:
        try:
            edit.GetLegacyIAccessiblePattern().SetValue(value)
        except Exception as exc:
            raise RuntimeError("Could not set the dialog file path.") from exc


def click_dialog_accept(dialog_hwnd: int, button_names: Sequence[str]) -> None:
    rect = get_dialog_accept_rect(dialog_hwnd, button_names)
    if rect is None:
        raise RuntimeError("Could not find the dialog confirmation button.")
    activate_window(dialog_hwnd)
    click_rect_center(rect)


def get_dialog_accept_rect(dialog_hwnd: int, button_names: Sequence[str]) -> tuple[int, int, int, int] | None:
    dialog = auto.ControlFromHandle(dialog_hwnd)
    button = dialog.ButtonControl(AutomationId="1")
    if not button.Exists(maxSearchSeconds=0.5):
        for name in button_names:
            button = dialog.ButtonControl(Name=name)
            if button.Exists(maxSearchSeconds=0.5):
                break
    if not button.Exists(maxSearchSeconds=0.5):
        return None
    rect = button.BoundingRectangle
    return (rect.left, rect.top, rect.right, rect.bottom)


def wait_for_window_closed(hwnd: int, timeout: float) -> bool:
    end_time = time.time() + timeout
    while time.time() < end_time:
        if not win32gui.IsWindow(hwnd):
            return True
        if not win32gui.IsWindowVisible(hwnd):
            return True
        time.sleep(0.1)
    return False


def find_ephemeral_kakao_popup(
    preferred_pid: int | None = None,
    exclude_hwnds: Sequence[int] = (),
    max_width: int = 520,
    max_height: int = 340,
) -> WindowInfo | None:
    excluded = set(exclude_hwnds)
    candidates: list[WindowInfo] = []
    for win in iter_top_windows():
        if win.hwnd in excluded:
            continue
        if win.class_name != "EVA_Window_Dblclk":
            continue
        if win.title:
            continue
        left, top, right, bottom = win.rect
        width = right - left
        height = bottom - top
        if width <= 0 or height <= 0:
            continue
        if width > max_width or height > max_height:
            continue
        candidates.append(win)
    if not candidates:
        return None
    if preferred_pid is not None:
        for candidate in candidates:
            if candidate.pid == preferred_pid:
                return candidate
    return candidates[0]


def wait_for_ephemeral_kakao_popup(
    preferred_pid: int | None,
    exclude_hwnds: Sequence[int],
    timeout: float,
) -> WindowInfo | None:
    end_time = time.time() + timeout
    while time.time() < end_time:
        popup = find_ephemeral_kakao_popup(preferred_pid=preferred_pid, exclude_hwnds=exclude_hwnds)
        if popup is not None:
            return popup
        time.sleep(0.1)
    return None


def dismiss_dialog_with_accept(dialog_hwnd: int, button_names: Sequence[str], timeout: float = 3.0) -> None:
    click_dialog_accept(dialog_hwnd, button_names)
    if wait_for_window_closed(dialog_hwnd, timeout):
        return
    rect = get_dialog_accept_rect(dialog_hwnd, button_names)
    if rect is not None:
        activate_window(dialog_hwnd)
        click_rect_center(rect)
        if wait_for_window_closed(dialog_hwnd, timeout):
            return
    raise RuntimeError("The dialog confirmation button was triggered, but the dialog did not close.")


def ensure_existing_file(path: str) -> Path:
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise RuntimeError(f"Attachment file not found: {file_path}")
    return file_path
