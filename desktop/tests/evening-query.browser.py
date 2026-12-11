"""Verify the text prompt in an isolated Mise Windows installation."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from tempfile import gettempdir, mkdtemp
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright
import requests


def close_window(process):
    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

    @callback
    def close_owned_window(handle, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == process.pid:
            user32.PostMessageW(handle, 0x0010, 0, 0)  # WM_CLOSE
        return True

    user32.EnumWindows(close_owned_window, 0)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait(timeout=10)


@contextmanager
def isolated_profile():
    temporary = Path(gettempdir()).resolve()
    profile = Path(mkdtemp(prefix="mise-evening-", dir=temporary)).resolve()
    assert profile.parent == temporary and profile.name.startswith("mise-evening-"), profile
    try:
        yield profile
    finally:
        # Windows can keep SQLite and WebView2 handles briefly after the shell exits.
        deadline = monotonic() + 10
        while profile.exists():
            try:
                shutil.rmtree(profile)
            except OSError:
                if monotonic() >= deadline:
                    raise
                sleep(.1)


def verify(page, baseline):
    panel = page.get_by_role("region", name="Пульт на вечер")
    field = panel.get_by_role("textbox", name="Какой фильм ищете")
    rows = panel.locator(".tonight-row")
    interpretation = panel.locator(".tonight-interpreted")
    results = panel.locator(".tonight-results")
    expect(field).to_be_visible(timeout=120_000)

    def submit(query, *, click=False):
        field.fill(query)
        started = monotonic()
        if click:
            panel.get_by_role("button", name="Подобрать", exact=True).click()
        else:
            field.press("Enter")
        expect(results).to_have_attribute("aria-busy", "false", timeout=30_000)
        print(f"{monotonic() - started:.3f}s | {query} | {interpretation.all_text_contents()} | "
              f"{rows.all_text_contents()}", flush=True)

    submit("Лёгкая комедия до 90 минут", click=True)
    expect(interpretation).to_contain_text("комедия")
    expect(interpretation).to_contain_text("90")
    expect(rows.first).to_be_visible()
    submit("Что-нибудь смешное на полтора часа")
    expect(interpretation).to_contain_text("90")
    if not baseline:
        expect(interpretation).to_contain_text("комедия")
        submit("Хочу посмеяться, есть только час")
        expect(interpretation).to_contain_text("до 60 мин")
        expect(rows.first).to_be_visible()
    submit("Напряжённый триллер, только не ужасы", click=True)
    expect(interpretation).to_contain_text("триллер")
    if baseline:
        expect(interpretation).to_contain_text(re.compile(r"· ужасы"))
        expect(rows.first).to_be_visible()
        return
    expect(interpretation).to_contain_text("без жанра «ужасы»")
    expect(rows.first).to_be_visible()
    submit("Что-нибудь хорошее на вечер после 2020")
    expect(panel.get_by_text("Какой жанр вам хочется посмотреть?")).to_be_visible()
    expect(rows).to_have_count(0)
    panel.get_by_role("button", name="Комедия", exact=True).click()
    expect(rows.first).to_be_visible(timeout=30_000)
    expect(interpretation).to_contain_text("комедия")
    expect(interpretation).to_contain_text("2021")
    expect(field).to_have_value("Что-нибудь хорошее на вечер после 2020")
    submit("Триллер без ужасов до 1 минуты", click=True)
    expect(panel.get_by_text("Подходящих фильмов по этим условиям нет.")).to_be_visible()
    expect(panel.get_by_text(re.compile(r"Попробуйте увеличить лимит до \d+ минут"))).to_be_visible()
    expect(rows).to_have_count(0)


def main(executable, baseline):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with isolated_profile() as profile:
        env = dict(os.environ, CINEAI_HOME=str(profile / "catalog"),
                   WEBVIEW2_USER_DATA_FOLDER=str(profile / "webview"),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-address=127.0.0.1 --remote-debugging-port={port}")
        address = f"http://127.0.0.1:{port}"
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        started = monotonic()
        process = subprocess.Popen([str(executable)], cwd=executable.parent, env=env, startupinfo=startup)
        try:
            deadline = started + 45
            with requests.Session() as connection:
                connection.trust_env = False
                while monotonic() < deadline:
                    try:
                        connection.get(address + "/json/version", timeout=1).raise_for_status()
                        break
                    except requests.RequestException:
                        if process.poll() is not None:
                            raise RuntimeError(f"Mise exited with code {process.returncode}")
                        sleep(.3)
                else:
                    raise RuntimeError("The isolated Mise WebView2 did not start")
            with sync_playwright() as playwright:
                browser = playwright.chromium.connect_over_cdp(address, timeout=10000)
                page = browser.contexts[0].pages[0]
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                expect(page.get_by_role("heading", name="Пульт на вечер")).to_be_visible(timeout=120_000)
                print(f"{monotonic() - started:.3f}s | Mise displayed the evening panel", flush=True)
                verify(page, baseline)
                assert not errors, errors
                browser.close()
        finally:
            if process.poll() is None:
                close_window(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--baseline", action="store_true", help="Reproduce the v1.16.1 regression")
    args = parser.parse_args()
    main(args.executable.resolve(strict=True), args.baseline)
