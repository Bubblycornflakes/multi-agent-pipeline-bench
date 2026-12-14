"""Screenshot the trace viewer.  uv run --with playwright python scripts/screenshot.py <task> <system> <fault>"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
task, system, fault = sys.argv[1:4]
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1100, "height": 1000}, device_scale_factor=1.5, color_scheme="light")
    page.goto(f"{(ROOT / 'docs' / 'viewer.html').as_uri()}?task={task}&system={system}&fault={fault}")
    page.screenshot(path=ROOT / "docs" / "img" / "viewer.png")
    browser.close()
