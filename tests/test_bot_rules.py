import sys
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

import apply
import ai
import linkedin
import main as bot_main


class ApplicationAnswerTests(unittest.TestCase):
    def test_comfort_questions_use_saved_yes_answer(self):
        questions = (
            "Are you comfortable working from the office?",
            "Please confirm: Are you comfortable with night shifts?",
        )
        for question in questions:
            with self.subTest(question=question):
                self.assertEqual(apply.rule_answer(question, {}), "Yes")
    def test_unlimited_application_attempts_do_not_hit_run_cap(self):
        self.assertFalse(bot_main.application_limit_reached(1000, None))
        self.assertFalse(bot_main.application_limit_reached(4, 5))
        self.assertTrue(bot_main.application_limit_reached(5, 5))

    def test_saved_answers_match_question_variants(self):
        profile = {
            "willing_to_take_drug_test": False,
            "has_valid_drivers_license": True,
            "bachelors_degree": True,
        }
        cases = {
            "Are you willing to take a drug test, in accordance with local law/regulations?": "No",
            "Do you have a valid driver's license?": "Yes",
            "Have you completed the following level of education: Bachelor's Degree?": "Yes",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(apply.rule_answer(question, profile), expected)
                self.assertEqual(
                    apply.decide(question, ["Yes", "No"], profile, {"title": "QA Lead", "company": "Example"}),
                    expected,
                )

    def test_user_supplied_application_answers(self):
        profile = {
            "highest_education_qualification": "B.Tech",
            "pan_number": "TESTPAN1234X",
            "ok_with_job_location": True,
            "current_salary": 1225000,
            "previously_worked_here": False,
            "employee_referral": "NA",
            "generic_enter_your_answer": "NA",
        }
        cases = {
            "What is your highest education qualification?": "B.Tech",
            "Degree": "B.Tech",
            "Kindly enter National ID number OR PAN": "TESTPAN1234X",
            "Please enter your PAN": "TESTPAN1234X",
            "Are you OK with the specified job location? This includes relocation, if applicable.": "Yes",
            "What is your current CTC?": "1225000",
            "Have you previously worked at this company?": "No",
            "Employee Referral": "NA",
            "Please enter your other details": "NA",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(apply.rule_answer(question, profile), expected)

    def test_user_supplied_location_source_and_notice_dropdown_answers(self):
        profile = {
            "preferred_work_locations": ["Noida", "Gurgaon"],
            "how_heard_about_position": "Others",
            "notice_period_days": 4,
            "notice_period_dropdown": "Negotiable",
            "work_authorized": True,
        }
        self.assertEqual(
            apply.decide(
                "What is your preferred location to work? (select all that apply)",
                ["Mumbai", "Gurgaon", "Noida"],
                profile,
                {},
            ),
            "Noida",
        )
        self.assertEqual(
            apply.decide(
                "How did you hear about this position?",
                ["Employee Referral", "Others", "LinkedIn"],
                profile,
                {},
            ),
            "Others",
        )
        self.assertEqual(
            apply.decide(
                "What is your notice period?",
                ["Immediate", "Negotiable", "30 days"],
                profile,
                {},
            ),
            "Negotiable",
        )
        self.assertEqual(
            apply.rule_answer("How soon can you join us? (in Days)", profile),
            "4",
        )
        self.assertEqual(
            apply.rule_answer("In how many days can you join if we go ahead?", profile),
            "4",
        )
        self.assertEqual(
            apply.rule_answer("Are you legally authorized to work here?", profile),
            "Yes",
        )

    def test_numeric_experience_answer_selects_matching_range(self):
        profile = {"qa_testing_years": 9}
        options = ["0-2 years", "3 to 5 years", "6-10 years", "10+ years"]
        answer = apply.decide(
            "How many years of relevant work experience do you have?",
            options,
            profile,
            {},
        )
        self.assertEqual(apply.pick_index(options, answer), 2)

    def test_radio_group_text_extracts_question_from_options_and_validation(self):
        question = apply.radio_question_text(
            "Are you willing to take a drug test, in accordance with local law/regulations? "
            "Yes No This field is required",
            ["Yes", "No"],
        )
        self.assertIn("drug test", question.lower())

    def test_salary_and_experience_answers_follow_profile_rules(self):
        profile = {
            "current_salary": 1225000,
            "expected_salary": 1500000,
            "qa_testing_years": 9,
            "manual_testing_years": 9,
            "automation_testing_years": 3.5,
            "other_experience_years": 3,
            "total_years_experience": "10+",
        }
        cases = {
            "What is your current CTC?": "1225000",
            "What is your expected CTC?": "1500000",
            "What is your expected monthly salary?": "125000",
            "How many years of relevant experience do you have?": "9",
            "How many years in QA?": "9",
            "How many years of manual testing experience?": "9",
            "How many years of automation testing experience?": "3.5",
            "How many years were in a supervisory or senior quality role?": "3",
            "How many years of experience do you have?": "9",
            "How many years of total experience do you have?": "10+",
            "How many years of unrelated experience do you have?": "3",
            "How many years of sales experience do you have?": "3",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(
                    apply.rule_answer(question, profile, {"title": "QA Lead"}),
                    expected,
                )
        self.assertIsNone(apply.rule_answer("How many customer audits have you attended?", profile))

    def test_profile_contact_and_employment_answers(self):
        profile = {
            "first_name": "Test",
            "last_name": "Candidate",
            "full_name": "Test Candidate",
            "preferred_name": "Test",
            "email": "primary@example.test",
            "secondary_email": "secondary@example.test",
            "phone": "+91 70000 00000",
            "secondary_phone": "+91 71111 11111",
            "phone_country_code": "+91",
            "city": "Lucknow",
            "application_city": "Noida",
            "state": "Uttar Pradesh",
            "country": "India",
            "current_location": "Lucknow, Uttar Pradesh, India",
            "linkedin_url": "https://linkedin.example/test",
            "github_url": "https://github.example/test",
            "website_url": "https://portfolio.example/test",
            "date_of_birth": "1993-07-15",
            "gender": "Male",
            "marital_status": "Married",
            "current_title": "Senior QA Lead",
            "current_designation": "QA Manager",
            "current_company": "Example Employer",
            "current_tenure": "Nov 2023 - Present",
            "notice_period_days": 4,
            "immediate_joiner": True,
            "willing_to_relocate": True,
            "flexible_shifts": True,
            "willing_to_travel": True,
            "previously_worked_here": False,
            "has_relatives_or_referrals": False,
            "has_non_compete_or_bond": False,
        }
        cases = {
            "Preferred name": "Test",
            "Secondary email": "secondary@example.test",
            "Secondary phone": "+91 71111 11111",
            "Country code": "+91",
            "Current location": "Lucknow, Uttar Pradesh, India",
            "Location (city)*": "Noida",
            "City": "Lucknow",
            "State": "Uttar Pradesh",
            "Country": "India",
            "Date of birth": "1993-07-15",
            "Marital status": "Married",
            "Gender": "Male",
            "Current designation": "QA Manager",
            "Headline": "Senior QA Lead",
            "Current employer": "Example Employer",
            "Current tenure": "Nov 2023 - Present",
            "How soon can you join us? (in Days)": "4",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(apply.rule_answer(question, profile), expected)

        yes_no_cases = {
            "Are you an immediate joiner?": "Yes",
            "Are you willing to relocate?": "Yes",
            "Are you open to night shifts?": "Yes",
            "Are you willing to travel?": "Yes",
            "Have you previously worked at this company?": "No",
            "Do you have relatives or referrals at this company?": "No",
            "Do you have a non-compete, bond, or notice buyout?": "No",
        }
        for question, expected in yes_no_cases.items():
            with self.subTest(question=question):
                self.assertEqual(apply.rule_answer(question, profile), expected)

    def test_ai_scenario_answers_use_profile_specific_cache_and_qa_guidance(self):
        question = "How would you test a new checkout flow?"
        job = {"title": "QA Lead", "company": "Example"}
        with TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "answers.json"
            with (
                patch.object(ai, "CACHE", cache_path),
                patch.object(ai, "enabled", return_value=True),
                patch.object(ai, "_ask", side_effect=["Answer for 9 years", "Answer for 10 years"]) as ask,
            ):
                first = ai.answer({"qa_testing_years": 9}, question, None, job)
                second = ai.answer({"qa_testing_years": 10}, question, None, job)

        self.assertEqual(first, "Answer for 9 years")
        self.assertEqual(second, "Answer for 10 years")
        self.assertEqual(ask.call_count, 2)
        system_prompt = ask.call_args_list[0].args[0]
        self.assertIn("scenario-based QA/testing questions", system_prompt)
        self.assertIn("Do not present hypothetical actions as past experience", system_prompt)
        self.assertIn("never choose an option randomly", system_prompt)

    def test_unconfigured_work_authorization_is_not_guessed_by_ai(self):
        with patch("apply.ai.answer", side_effect=AssertionError("should not guess")):
            answer = apply.decide(
                "Are you legally authorized to work here?",
                ["Yes", "No"],
                {},
                {},
            )
        self.assertIsNone(answer)

    def test_unconfigured_license_and_demographic_answers_are_not_guessed(self):
        with patch("apply.ai.answer", side_effect=AssertionError("should not guess")):
            license_answer = apply.decide(
                "Do you have a valid driver's license?",
                ["Yes", "No"],
                {},
                {},
            )
            demographic_answer = apply.decide(
                "What is your gender?",
                ["Male", "Female"],
                {},
                {},
            )
        self.assertIsNone(license_answer)
        self.assertIsNone(demographic_answer)

    def test_search_url_pins_india_geo_id(self):
        cfg = {
            "search": {
                "location": "India",
                "location_geo_id": "102713980",
                "easy_apply_only": True,
                "date_posted": "past_week",
            }
        }
        url = linkedin.build_url(cfg, "Quality Assurance Engineer", 0)
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query["location"], ["India"])
        self.assertEqual(query["geoId"], ["102713980"])
        self.assertEqual(parse_qs(urlparse(linkedin.build_url(cfg, "Test Lead", 25)).query)["start"], ["25"])

    def test_job_title_searches_include_requested_roles(self):
        titles = (Path(__file__).resolve().parents[1] / "config" / "job_titles.txt").read_text(
            encoding="utf-8"
        ).splitlines()
        self.assertEqual(titles[0], "QA Lead")
        for title in ("Test Lead", "Software Tester", "Quality Assurance Lead"):
            with self.subTest(title=title):
                self.assertIn(title, titles)


if __name__ == "__main__":
    unittest.main()
