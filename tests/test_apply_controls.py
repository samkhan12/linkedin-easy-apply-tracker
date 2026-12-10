import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

import apply
from playwright.async_api import async_playwright


class ApplyControlTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.page = await self.browser.new_page()

    async def asyncTearDown(self):
        await self.browser.close()
        await self.playwright.stop()

    async def test_remove_confirmation_is_clicked_only_inside_easy_apply_form(self):
        await self.page.set_content("""
            <button id="outside" onclick="document.body.dataset.outsideRemoved='true'">Remove</button>
            <div id="easy-apply">
              <div class="education" data-section="education">
                <button onclick="showRemove('education')">Delete Education</button>
              </div>
              <div class="experience" data-section="experience">
                <button onclick="showRemove('experience')">Delete Experience</button>
              </div>
              <div class="direct-remove" data-section="direct">
                <button onclick="this.parentElement.remove()">Remove Education</button>
              </div>
            </div>
            <script>
              function showRemove(section) {
                const dialog = document.createElement('div');
                dialog.className = 'confirmation-modal';
                dialog.innerHTML = '<p>Remove from your application?</p><button>Remove</button>';
                dialog.querySelector('button').onclick = () => {
                  document.querySelector(`[data-section="${section}"]`).remove();
                  dialog.remove();
                };
                document.body.append(dialog);
              }
            </script>
        """)

        await apply.delete_application_sections(self.page, self.page.locator("#easy-apply"))

        self.assertEqual(await self.page.locator("#easy-apply [data-section]").count(), 0)
        self.assertNotEqual(
            await self.page.locator("body").get_attribute("data-outside-removed"),
            "true",
        )
        self.assertEqual(await self.page.locator("#outside").count(), 1)

    async def test_optional_fields_stay_blank_and_declarations_are_checked(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <label for="optional">Optional comment</label>
              <input id="optional">
              <label for="required">Required answer*</label>
              <input id="required" required>
              <label for="optional-select">Optional category</label>
              <select id="optional-select">
                <option value="">Select</option>
                <option value="one">One</option>
              </select>
              <fieldset>
                <legend>Optional contact preference</legend>
                <label><input type="radio" name="preference" value="yes">Yes</label>
                <label><input type="radio" name="preference" value="no">No</label>
              </fieldset>
              <label><input id="declare" type="checkbox">I hereby declare all information is accurate</label>
              <label><input id="confirmed" type="checkbox">Confirmed</label>
            </div>
        """)
        modal = self.page.locator("#easy-apply")

        missing = await apply.fill_modal(
            self.page, modal, {}, {"title": "QA Lead"}, "unused-resume.pdf", use_ai=False
        )

        self.assertEqual(len(missing), 1)
        self.assertIn("Required answer", missing[0])
        self.assertEqual(await self.page.locator("#optional").input_value(), "")
        self.assertEqual(await self.page.locator("#optional-select").input_value(), "")
        self.assertEqual(await self.page.locator("input[name=preference]:checked").count(), 1)
        self.assertEqual(
            await self.page.locator("input[name=preference]:checked").get_attribute("value"),
            "yes",
        )
        self.assertTrue(await self.page.locator("#declare").is_checked())
        self.assertTrue(await self.page.locator("#confirmed").is_checked())

    async def test_confirmed_checkbox_is_detected_from_adjacent_text(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <div class="checkbox-row">
                <input id="confirmed" type="checkbox" style="position: absolute; left: -10000px">
                <span>Confirmed</span>
              </div>
            </div>
        """)

        missing = await apply.fill_modal(
            self.page,
            self.page.locator("#easy-apply"),
            {},
            {"title": "QA Lead"},
            "unused-resume.pdf",
            use_ai=False,
        )

        self.assertEqual(missing, [])
        self.assertTrue(await self.page.locator("#confirmed").is_checked())

    async def test_i_consent_checkbox_is_detected_from_adjacent_text(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <div class="checkbox-row">
                <input id="consent" type="checkbox" style="position: absolute; left: -10000px">
                <span>I consent</span>
              </div>
            </div>
        """)

        missing = await apply.fill_modal(
            self.page,
            self.page.locator("#easy-apply"),
            {},
            {"title": "QA Lead"},
            "unused-resume.pdf",
            use_ai=False,
        )

        self.assertEqual(missing, [])
        self.assertTrue(await self.page.locator("#consent").is_checked())

    async def test_single_checkbox_is_checked_but_multi_option_group_is_left_unchanged(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <div data-test-form-element>
                <label><input id="single" type="checkbox">Available to start in 4 days</label>
              </div>
              <fieldset>
                <legend>Which tools have you used?</legend>
                <label><input type="checkbox" name="tools" value="a">Tool A</label>
                <label><input type="checkbox" name="tools" value="b">Tool B</label>
              </fieldset>
            </div>
        """)

        missing = await apply.fill_modal(
            self.page,
            self.page.locator("#easy-apply"),
            {},
            {"title": "QA Lead"},
            "unused-resume.pdf",
            use_ai=False,
        )

        self.assertEqual(missing, [])
        self.assertTrue(await self.page.locator("#single").is_checked())
        self.assertEqual(await self.page.locator('input[name="tools"]:checked').count(), 0)

    async def test_unanswered_yes_no_radio_defaults_to_yes(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <fieldset>
                <legend>Are you legally authorized to work here? *</legend>
                <div class="radio-option">
                  <input type="radio" name="work_authorized" value="yes" required><span>Yes</span>
                </div>
                <div class="radio-option">
                  <input type="radio" name="work_authorized" value="no"><span>No</span>
                </div>
              </fieldset>
            </div>
        """)

        with patch("apply.ai.answer", return_value=None):
            missing = await apply.fill_modal(
                self.page,
                self.page.locator("#easy-apply"),
                {},
                {"title": "QA Lead"},
                "unused-resume.pdf",
                use_ai=True,
            )

        self.assertEqual(missing, [])
        self.assertEqual(
            await self.page.locator('input[name="work_authorized"]:checked').get_attribute("value"),
            "yes",
        )

    async def test_discard_closes_an_already_open_save_application_prompt(self):
        await self.page.set_content("""
            <div role="dialog" id="save-prompt">
              <p>Save this application?</p>
              <button onclick="this.parentElement.remove()">Discard</button>
            </div>
        """)

        await apply.discard(self.page)

        self.assertEqual(await self.page.locator("#save-prompt").count(), 0)

    async def test_follow_company_checkbox_can_be_enabled_for_explicit_submission(self):
        await self.page.set_content("""
            <div id="easy-apply">
              <div class="checkbox-row">
                <input id="follow-company-checkbox" type="checkbox" style="position: absolute; left: -10000px">
                <span>Follow Example Company</span>
                <span>Confirm</span>
                <span>Confirmed</span>
              </div>
            </div>
        """)

        await apply.set_follow_company(self.page.locator("#easy-apply"), True)

        self.assertTrue(await self.page.locator("#follow-company-checkbox").is_checked())

    async def test_missing_follow_checkbox_does_not_block_application(self):
        await self.page.set_content('<div id="easy-apply"><p>No follow option</p></div>')

        await apply.set_follow_company(self.page.locator("#easy-apply"), True)

    async def test_continue_interstitial_is_clicked_but_apply_step_is_left_for_flow(self):
        await self.page.set_content("""
            <div role="dialog" id="interstitial">
              <p>Continue to your application</p>
              <button onclick="this.parentElement.dataset.continued='true'">Continue</button>
            </div>
            <div role="dialog" id="apply">
              <h2>Apply to Example</h2>
              <button onclick="this.dataset.continued='true'">Continue</button>
            </div>
        """)

        self.assertTrue(await apply.click_continue_interstitial(self.page))
        self.assertEqual(
            await self.page.locator("#interstitial").get_attribute("data-continued"),
            "true",
        )
        self.assertIsNone(
            await self.page.locator("#apply button").get_attribute("data-continued")
        )

    async def test_easy_apply_button_fallback_ignores_hidden_controls(self):
        await self.page.set_content("""
            <button style="display:none">Easy Apply</button>
        """)

        self.assertIsNone(await apply.find_apply_button(self.page, timeout=100))

    async def test_continue_is_selected_instead_of_composite_job_card_button(self):
        await self.page.set_content("""
            <button id="job-card">Senior Group Manager - WNS, Noida (On-site) Easy Apply</button>
            <button id="continue">Continue</button>
        """)

        button = await apply.find_apply_button(self.page, timeout=100)

        self.assertIsNotNone(button)
        self.assertEqual(await button.get_attribute("id"), "continue")


if __name__ == "__main__":
    unittest.main()
