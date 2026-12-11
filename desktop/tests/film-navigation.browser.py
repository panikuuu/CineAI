"""Run against the built desktop frontend with Python Playwright and Chromium."""

import json
import os
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]
DIST = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else ROOT / "desktop" / "dist"
ORIGIN = "http://127.0.0.1:1421"
FRAME = ROOT / "data" / "backdrops" / "157336.jpg"


def film(id, title, scene=""):
    return {
        "id": id, "title": title, "original_title": title, "year": 2024,
        "genres": "Драма", "facets": [], "director": "", "cast": "", "overview": "Синопсис",
        "tags": "", "rating": 8, "votes": 200, "runtime": 100, "poster_url": "",
        "backdrop_url": f"https://image.tmdb.org/t/p/w1280/{scene}.jpg" if scene else "",
    }


READY = film(900000001, "Фильм с панорамой", "ready")
ABSENT = film(900000002, "Фильм без панорамы")
SLOW = film(900000003, "Фильм с медленной панорамой", "slow")
BOOT = {
    "user": {
        "username": None, "needs_onboarding": False, "watch_ids": [], "favorite_ids": [],
        "ratings": {}, "rating_details": {}, "seen_ids": [], "less_ids": [],
    },
    "home": {"featured": [READY, ABSENT, SLOW], "best": [], "recent": [], "collections": {}},
}


class FilmNavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DIST / "index.html").is_file():
            raise RuntimeError(f"Build the desktop frontend before running this test: {DIST}")
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel=os.environ.get("MISE_BROWSER_CHANNEL", "chrome"), headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        context = self.browser.new_context(viewport={"width": 1240, "height": 820})
        self.addCleanup(context.close)
        page = self.page = context.new_page()
        self.held = []
        self.allow_slow = False
        self.errors = []
        self.addCleanup(self.abort_held)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.route(f"{ORIGIN}/**", self.serve_build)
        page.route(re.compile(r"https://image\.tmdb\.org/.*/ready\.jpg$"), lambda route: route.fulfill(path=FRAME))
        page.route(re.compile(r"https://image\.tmdb\.org/.*/slow\.jpg$"), self.serve_slow)
        page.add_init_script(f"""
            window.__TAURI_INTERNALS__ = {{
              invoke: (_command, {{method, params}}) => {{
                switch (method) {{
                  case "bootstrap": return Promise.resolve({json.dumps(BOOT)});
                  case "catalog": return Promise.resolve({{movies: [], genres: [], page: 1, pages: 1, total: 0}});
                  case "recommendations": return Promise.resolve({{for_you: [], anchors: [], series: [],
                    anchor_series: [], moods: [], best: [], discovery: []}});
                  case "tonight": return Promise.resolve([]);
                  case "record_view": return Promise.resolve(null);
                  case "film_reviews": return Promise.resolve({{mine: null, local: [], external: [],
                    source_url: null, russian_excerpts: [], tmdb_url: ""}});
                  case "detail": return new Promise(resolve => {{
                    window.pendingDetail = params.id;
                    window.finishDetail = () => resolve({{
                      movie: {json.dumps(SLOW)}, similar_movies: [], franchise: null, next_to_watch: []
                    }});
                  }});
                  default: return Promise.reject(new Error("Unexpected RPC: " + method));
                }}
              }}
            }};
        """)
        page.goto(ORIGIN, wait_until="domcontentloaded")
        page.add_style_tag(content=".spotlight-progress { animation-play-state: paused !important }")
        self.hero = page.get_by_role("region", name="Фильм дня")
        self.scene = self.hero.locator(".spotlight-image")
        expect(self.scene).to_have_attribute("src", re.compile(r"/ready\.jpg$"))

    def serve_build(self, route):
        file = DIST / (urlparse(route.request.url).path.lstrip("/") or "index.html")
        if file.is_file():
            route.fulfill(path=file)
        else:
            route.fulfill(status=404)

    def serve_slow(self, route):
        if self.allow_slow:
            route.fulfill(path=FRAME)
        else:
            self.held.append(route)

    def finish_slow(self):
        self.allow_slow = True
        while self.held:
            self.held.pop().fulfill(path=FRAME)

    def abort_held(self):
        while self.held:
            self.held.pop().abort()

    def pick(self, movie):
        self.hero.get_by_role("button", name=movie["title"], exact=True).click()

    def expect_current(self, movie):
        expect(self.hero.get_by_role("heading", level=2)).to_have_text(movie["title"], timeout=500)
        expect(self.hero.get_by_role("button", name=movie["title"], exact=True)).to_have_attribute("aria-current", "true")

    def test_selects_current_title_and_fallback_while_panorama_is_pending(self):
        self.pick(SLOW)
        self.expect_current(SLOW)
        expect(self.hero.locator(".spotlight-poster .type-poster b")).to_have_text(SLOW["title"])
        expect(self.hero.locator('img[src$="/ready.jpg"]')).to_have_count(0)
        self.hero.get_by_role("button", name="О фильме", exact=True).click()
        expect(self.page.get_by_role("complementary", name="Быстрый просмотр фильма")
               .get_by_role("heading", name=SLOW["title"], exact=True)).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_late_panorama_does_not_replace_the_latest_film(self):
        for movie in [SLOW, ABSENT, READY, ABSENT]:
            self.pick(movie)
            self.expect_current(movie)
        self.assertTrue(self.held, "A panorama request was in flight during switching")
        with self.page.expect_request_finished(lambda request: request.url.endswith("/slow.jpg")):
            self.finish_slow()
        self.expect_current(ABSENT)
        expect(self.hero.locator(".spotlight-poster .type-poster b")).to_have_text(ABSENT["title"])
        expect(self.hero.locator(".spotlight img")).to_have_count(0)
        self.pick(READY)
        self.expect_current(READY)
        expect(self.scene).to_have_attribute("src", re.compile(r"/ready\.jpg$"))
        self.assertEqual(self.errors, [])

    def test_detail_keeps_its_poster_until_its_panorama_loads(self):
        self.pick(SLOW)
        expect(self.hero.get_by_role("heading", level=2)).to_have_text(SLOW["title"])
        self.hero.get_by_role("button", name="О фильме", exact=True).click()
        self.page.get_by_role("complementary", name="Быстрый просмотр фильма") \
            .get_by_role("button", name="О фильме", exact=True).click()
        dialog = self.page.get_by_role("dialog", name=SLOW["title"], exact=True)
        cover = dialog.locator(".film-cover")
        self.page.wait_for_function(f"window.pendingDetail === {SLOW['id']}")
        expect(cover.get_by_role("heading", name=SLOW["title"])).to_be_visible()
        expect(cover.locator(".type-poster b")).to_have_text(SLOW["title"], timeout=500)
        self.finish_slow()
        expect(cover.locator(".film-cover-scene")).to_be_visible()
        expect(cover.locator(".type-poster b")).to_have_count(0)
        self.page.evaluate("window.finishDetail()")
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
