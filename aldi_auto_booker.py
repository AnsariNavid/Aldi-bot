#!/usr/bin/env python3
"""
Automate booking the +1 GB option in ALDI TALK customer portal.

Usage examples:
  python3 aldi_auto_booker.py \
    --username "015757343682" \
    --password "1374nn..AAansari" \
    --headless

  ALDI_USERNAME=... ALDI_PASSWORD=... python3 aldi_auto_booker.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from typing import Iterable

from playwright.sync_api import Frame, Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

DEFAULT_URL = "https://www.alditalk-kundenportal.de/portal/auth/uebersicht/"


@dataclass
class Config:
    username: str
    password: str
    url: str
    headless: bool
    timeout_ms: int
    screenshot_dir: str


def parse_args() -> Config:
    parser = argparse.ArgumentParser(description="Book +1 GB on ALDI TALK portal")
    parser.add_argument("--username", default=os.getenv("ALDI_USERNAME"), help="Portal username / phone number")
    parser.add_argument("--password", default=os.getenv("ALDI_PASSWORD"), help="Portal password")
    parser.add_argument("--url", default=os.getenv("ALDI_URL", DEFAULT_URL), help="Login URL")
    parser.add_argument("--headless", action="store_true", default=True, help="Run browser headless")
    parser.add_argument("--headed", action="store_false", dest="headless", help="Run browser with UI")
    parser.add_argument("--timeout-ms", type=int, default=int(os.getenv("ALDI_TIMEOUT_MS", "30000")))
    parser.add_argument("--screenshot-dir", default=os.getenv("ALDI_SCREENSHOT_DIR", "screenshots"))
    args = parser.parse_args()

    if not args.username or not args.password:
        parser.error("username and password are required (via args or env vars ALDI_USERNAME/ALDI_PASSWORD)")

    return Config(
        username=args.username,
        password=args.password,
        url=args.url,
        headless=args.headless,
        timeout_ms=args.timeout_ms,
        screenshot_dir=args.screenshot_dir,
    )


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _save(page: Page, screenshot_dir: str, name: str) -> None:
    _ensure_dir(screenshot_dir)
    page.screenshot(path=f"{screenshot_dir}/{name}.png", full_page=True)


def first_visible(locators: Iterable[Locator]) -> Locator | None:
    for locator in locators:
        try:
            if locator.first.is_visible(timeout=1200):
                return locator.first
        except Exception:
            continue
    return None


def dismiss_cookie_banner(page: Page) -> None:
    candidates = [
        page.get_by_role("button", name=re.compile(r"(Alle akzeptieren|Akzeptieren|Zustimmen)", re.I)),
        page.locator("button:has-text('Alle akzeptieren')"),
        page.locator("button:has-text('Akzeptieren')"),
    ]
    button = first_visible(candidates)
    if button:
        button.click()


def all_contexts(page: Page) -> list[Page | Frame]:
    return [page, *page.frames]


def find_login_fields(root: Page | Frame) -> tuple[Locator | None, Locator | None]:
    user_candidates = [
        root.get_by_label(re.compile(r"(Rufnummer|Benutzername|E-Mail|Telefon|Nutzer|Kundennummer)", re.I)),
        root.get_by_placeholder(re.compile(r"(Rufnummer|Benutzername|E-Mail|Telefon|Nutzer)", re.I)),
        root.locator("input[type='tel']"),
        root.locator("input[type='email']"),
        root.locator("input[name*='user' i], input[name*='login' i], input[id*='user' i], input[id*='login' i]"),
        root.locator("input[name*='msisdn' i], input[id*='msisdn' i], input[name*='rufnummer' i], input[id*='rufnummer' i]"),
    ]
    pass_candidates = [
        root.get_by_label(re.compile(r"Passwort", re.I)),
        root.get_by_placeholder(re.compile(r"Passwort", re.I)),
        root.locator("input[type='password']"),
    ]

    user_input = first_visible(user_candidates)
    pass_input = first_visible(pass_candidates)
    return user_input, pass_input


def login(page: Page, cfg: Config) -> None:
    page.goto(cfg.url, wait_until="domcontentloaded")
    dismiss_cookie_banner(page)

    user_input: Locator | None = None
    pass_input: Locator | None = None
    active_root: Page | Frame = page
    for root in all_contexts(page):
        user_candidate, pass_candidate = find_login_fields(root)
        if user_candidate and pass_candidate:
            user_input = user_candidate
            pass_input = pass_candidate
            active_root = root
            break

    if not user_input or not pass_input:
        raise RuntimeError("Could not find login fields.")

    user_input.fill(cfg.username)
    pass_input.fill(cfg.password)

    login_button = first_visible(
        [
            active_root.get_by_role("button", name=re.compile(r"(Anmelden|Login|Einloggen|Weiter)", re.I)),
            active_root.locator("button[type='submit']"),
            active_root.locator("input[type='submit']"),
        ]
    )

    if login_button:
        login_button.click()
    else:
        # Some portals submit on Enter instead of exposing a button in the same frame.
        pass_input.press("Enter")
    page.wait_for_load_state("networkidle")


def open_data_option(page: Page) -> None:
    # Try direct entry points first
    direct_links = [
        page.get_by_role("link", name=re.compile(r"(Optionen|Pakete|Tarifoption|Datenoption)", re.I)),
        page.get_by_role("button", name=re.compile(r"(Optionen|Pakete|Tarifoption|Datenoption)", re.I)),
    ]

    entry = first_visible(direct_links)
    if entry:
        entry.click()
        page.wait_for_load_state("networkidle")


def find_plus_1gb_card(page: Page) -> Locator:
    # Find a card/item that includes +1 GB text
    option = page.locator(
        "*:has-text('+1 GB'), *:has-text('1 GB'), *:has-text('1GB'), *:has-text('Zusätzliches Datenvolumen')"
    ).first

    if not option.is_visible(timeout=5000):
        raise RuntimeError("Could not find +1 GB option on page.")

    return option


def click_book_inside(option: Locator) -> None:
    booking_controls = [
        option.get_by_role("button", name=re.compile(r"(Buchen|Jetzt buchen|Bestellen|Kaufen)", re.I)),
        option.get_by_role("link", name=re.compile(r"(Buchen|Jetzt buchen|Bestellen|Kaufen)", re.I)),
        option.locator("button:has-text('Buchen')"),
        option.locator("a:has-text('Buchen')"),
    ]
    button = first_visible(booking_controls)
    if not button:
        raise RuntimeError("Found +1 GB option but no booking button nearby.")
    button.click()


def confirm_booking(page: Page) -> None:
    confirm = first_visible(
        [
            page.get_by_role("button", name=re.compile(r"(Verbindlich buchen|Kostenpflichtig buchen|Bestätigen|Jetzt kostenpflichtig buchen)", re.I)),
            page.locator("button:has-text('Bestätigen')"),
        ]
    )
    if confirm:
        confirm.click()
        page.wait_for_load_state("networkidle")


def verify_result(page: Page) -> bool:
    success_text = page.locator("text=/gebucht|erfolgreich|aktiv/i")
    return success_text.first.is_visible(timeout=6000)


def main() -> int:
    cfg = parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=cfg.headless)
        context = browser.new_context(locale="de-DE")
        page = context.new_page()
        page.set_default_timeout(cfg.timeout_ms)

        try:
            login(page, cfg)
            _save(page, cfg.screenshot_dir, "01_after_login")

            open_data_option(page)
            _save(page, cfg.screenshot_dir, "02_options_page")

            option = find_plus_1gb_card(page)
            click_book_inside(option)
            confirm_booking(page)
            _save(page, cfg.screenshot_dir, "03_after_booking_click")

            if verify_result(page):
                print("SUCCESS: Booking appears to be completed.")
                return 0

            print("WARNING: Booking flow executed but success text was not detected.")
            return 2
        except PlaywrightTimeoutError as err:
            _save(page, cfg.screenshot_dir, "error_timeout")
            print(f"TIMEOUT: {err}", file=sys.stderr)
            return 1
        except Exception as err:  # noqa: BLE001
            _save(page, cfg.screenshot_dir, "error_general")
            print(f"ERROR: {err}", file=sys.stderr)
            return 1
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    raise SystemExit(main())
