import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

import linkedin
from playwright.async_api import async_playwright


class SearchResultOrderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.page = await self.browser.new_page()

    async def asyncTearDown(self):
        await self.browser.close()
        await self.playwright.stop()

    async def test_extracts_only_search_cards_in_visual_top_to_bottom_order(self):
        await self.page.set_content("""
            <div data-testid="lazy-column">
              <div role="button"><div componentkey="job-card-component-ref-101">
                <p>Selected, QA Lead - Top (Verified job)</p><p>QA Lead - Top</p>
                <p>Navtech</p><p>Hyderabad (On-site)</p><p>Easy Apply</p>
              </div></div>
              <div role="button"><div componentkey="job-card-component-ref-102">
                <p>Quality Assurance Engineer (Verified job)</p><p>Quality Assurance Engineer</p>
                <p>HCLSoftware</p><p>Noida (On-site)</p><p>Applied</p><p>Easy Apply</p>
              </div></div>
              <div role="button"><div componentkey="job-card-component-ref-103">
                <p>Test / QA Lead - Third</p><p>Test / QA Lead - Third</p>
                <p>Tata Consultancy Services</p><p>Bengaluru</p><p>Easy Apply</p>
              </div></div>
            </div>
            <aside><a href="/jobs/view/999/">Suggested job outside results</a></aside>
        """)

        cards = await linkedin.extract_search_cards(self.page)

        self.assertEqual(
            [(card["id"], card["title"]) for card in cards],
            [
                ("101", "QA Lead - Top"),
                ("102", "Quality Assurance Engineer"),
                ("103", "Test / QA Lead - Third"),
            ],
        )
        self.assertTrue(cards[1]["applied"])
        self.assertEqual(cards[1]["company"], "HCLSoftware")

    async def test_selects_unapplied_card_in_place_and_skips_applied_card(self):
        async def mock_search_page(route):
            await route.fulfill(
                status=200,
                content_type="text/html",
                body="""
                    <div data-testid="lazy-column">
                      <div role="button" onclick="history.pushState({}, '', '?currentJobId=201')">
                        <div componentkey="job-card-component-ref-201">
                          <p>QA Lead</p><p>Example Company</p><p>Easy Apply</p>
                        </div>
                      </div>
                      <div role="button"><div componentkey="job-card-component-ref-202">
                        <p>QA Lead - Applied</p><p>Example Company</p><p>Applied</p>
                      </div></div>
                    </div>
                """,
            )

        await self.page.route("https://www.linkedin.com/**", mock_search_page)
        await self.page.goto("https://www.linkedin.com/jobs/search-results/")

        already_applied = await linkedin.open_search_result(
            self.page, {"id": "201", "title": "QA Lead"}
        )
        self.assertFalse(already_applied)
        self.assertIn("currentJobId=201", self.page.url)

        already_applied = await linkedin.open_search_result(
            self.page, {"id": "202", "title": "QA Lead - Applied"}
        )
        self.assertTrue(already_applied)
        self.assertIn("currentJobId=201", self.page.url)


if __name__ == "__main__":
    unittest.main()
