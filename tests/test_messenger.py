import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

import messenger
from playwright.async_api import async_playwright


class MessengerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.page = await self.browser.new_page()
        self.cfg = {
            "limits": {"delay_between_actions": [0, 0]},
            "message": {
                "template": "Please consider my profile for this job role as have applied successfully"
            },
        }

    async def asyncTearDown(self):
        await self.browser.close()
        await self.playwright.stop()

    async def test_message_text_is_filled_without_sending_in_dry_run(self):
        await self.page.set_content("""
            <section>
              <h2>Meet the hiring team</h2>
              <a href="https://www.linkedin.com/in/recruiter/">Recruiter Example</a>
              <button id="message">Message</button>
            </section>
            <script>
              document.querySelector('#message').onclick = () => {
                const box = document.createElement('div');
                box.setAttribute('role', 'textbox');
                box.contentEditable = 'true';
                document.body.append(box);
                const send = document.createElement('button');
                send.textContent = 'Send';
                send.id = 'send';
                document.body.append(send);
                send.onclick = () => document.body.dataset.sent = 'true';
              };
            </script>
        """)
        recruiter, status, text = await messenger.message_recruiter(
            self.page,
            {"title": "QA Lead", "company": "Example"},
            {},
            self.cfg,
            dry_run=True,
        )
        self.assertEqual(recruiter, "Recruiter Example")
        self.assertEqual(status, "draft")
        self.assertEqual(text, self.cfg["message"]["template"])
        self.assertNotEqual(await self.page.locator("body").get_attribute("data-sent"), "true")

    async def test_premium_prompt_is_closed_without_sending(self):
        await self.page.set_content("""
            <section>
              <h2>Meet the hiring team</h2>
              <a href="https://www.linkedin.com/in/recruiter/">Recruiter Example</a>
              <button id="message">Message</button>
            </section>
            <script>
              document.querySelector('#message').onclick = () => {
                const modal = document.createElement('div');
                modal.setAttribute('role', 'dialog');
                modal.innerHTML = '<p>Hear back more often with Premium</p><button aria-label="Dismiss">X</button>';
                modal.querySelector('button').onclick = () => modal.remove();
                document.body.append(modal);
              };
            </script>
        """)
        recruiter, status, _ = await messenger.message_recruiter(
            self.page,
            {"title": "QA Lead", "company": "Example"},
            {},
            self.cfg,
        )
        self.assertEqual(recruiter, "Recruiter Example")
        self.assertEqual(status, "blocked_premium")
        self.assertEqual(await self.page.get_by_role("dialog").count(), 0)


if __name__ == "__main__":
    unittest.main()
