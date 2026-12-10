"""Easy Apply engine: fills each step of the modal from profile/rules/AI, then submits."""
import asyncio, random, re
from pathlib import Path
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
import ai


async def pause(cfg, kind="delay_between_actions"):
    lo, hi = cfg["limits"][kind]
    await asyncio.sleep(random.uniform(lo, hi))


def clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def radio_question_text(text, options):
    question = clean(text)
    for option in options:
        option = clean(option)
        if option:
            question = re.sub(
                rf"(?<!\w){re.escape(option)}(?!\w)", " ", question, flags=re.I
            )
    question = re.sub(r"\bthis field is required\b|\brequired\b", " ", question, flags=re.I)
    return clean(question).strip(" *")


def _val(v):
    return None if v in (None, "") else str(v)


def label_is_required(label):
    if re.search(r"\boptional\b", label, re.I):
        return False
    return bool(re.search(r"\*|\brequired\b", label, re.I))


async def control_is_required(control, label=""):
    if await control.get_attribute("required") is not None:
        return True
    if (await control.get_attribute("aria-required") or "").lower() == "true":
        return True
    return label_is_required(label)


async def confirm_section_removal(page, modal):
    prompt = page.get_by_text(
        re.compile(r"^\s*Remove\s+from\s+your\s+application\?\s*$", re.I)
    )
    try:
        await prompt.last.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        pass
    if await prompt.count() and await prompt.last.is_visible():
        scope = prompt.last
        for _ in range(8):
            scope = scope.locator("xpath=..")
            buttons = scope.get_by_role(
                "button", name=re.compile(r"^\s*Remove\s*$", re.I)
            )
            if await buttons.count():
                button = buttons.last
                if await button.is_visible() and await button.is_enabled():
                    await button.click(timeout=3000)
                    return True

    confirmation_roots = page.locator(
        f"{MODAL_SEL}, [role='alertdialog'], [aria-modal='true']"
    )
    remove_button = confirmation_roots.get_by_role(
        "button", name=re.compile(r"^\s*Remove\s*$", re.I)
    )
    try:
        await remove_button.last.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        remove_button = modal.get_by_role(
            "button", name=re.compile(r"^\s*Remove\s*$", re.I)
        )
        if not await remove_button.count():
            return False
        remove_button = remove_button.last
        if not await remove_button.is_visible():
            return False
    if not await remove_button.is_enabled():
        return False
    await remove_button.click(timeout=3000)
    return True


async def delete_application_sections(page, modal):
    """Remove requested profile sections only from the active Easy Apply form."""
    for section in ("Education", "Experience"):
        buttons = modal.get_by_role(
            "button",
            name=re.compile(rf"^\s*(?:Delete|Remove)\s+{section}\s*$", re.I),
        )
        for _ in range(await buttons.count()):
            button = buttons.first
            if not await button.is_visible() or not await button.is_enabled():
                break
            label = clean(await button.get_attribute("aria-label") or await button.inner_text())
            await button.click(timeout=3000)
            if re.match(r"^\s*Delete\b", label, re.I):
                if await confirm_section_removal(page, modal):
                    print("   [form] Confirmed section removal")
                else:
                    print("   [warning] Delete action did not show a Remove confirmation")
            print(f"   [form] Removed {section} entry from this application")


def yn(v):
    return "Yes" if v in (True, "yes", "Yes", "true", "True", 1) else "No"


def configured_yn(profile, key):
    value = profile.get(key)
    return yn(value) if key in profile and value not in (None, "") else None


def rule_answer(label, p, job=None):
    """Deterministic answers from the profile. Returns None when no rule applies."""
    l = label.lower()
    has = lambda *w: any(x in l for x in w)
    g = p.get
    if has("are you comfortable"): return "Yes"
    if has("national id", "national identification", "pan number", "permanent account number") or re.search(r"\bpan\b", l):
        return _val(g("pan_number"))
    if has("first name"): return _val(g("first_name"))
    if has("last name", "surname", "family name"): return _val(g("last_name"))
    if has("preferred name"): return _val(g("preferred_name"))
    if has("full name") or l.strip() in ("name", "name*"): return _val(g("full_name"))
    if has("email") and has("secondary"): return _val(g("secondary_email"))
    if has("email"): return _val(g("email"))
    if has("country code"): return _val(g("phone_country_code"))
    if has("phone", "mobile") and has("secondary"): return _val(g("secondary_phone"))
    if has("phone", "mobile"): return _val(g("phone"))
    if has("date of birth", "birth date", "dob"): return _val(g("date_of_birth"))
    if has("marital status"): return _val(g("marital_status"))
    if has("linkedin"): return _val(g("linkedin_url"))
    if has("github"): return _val(g("github_url"))
    if has("website", "portfolio", "personal site"): return _val(g("website_url"))
    if has("zip", "postal"): return _val(g("zip"))
    if has("preferred work location", "preferred location", "location to work"):
        locations = g("preferred_work_locations") or []
        return _val(locations[0] if isinstance(locations, list) and locations else locations)
    if has("location") and has("city"):
        return _val(g("application_city")) or _val(g("city"))
    if has("city"): return _val(g("city"))
    if "current location" in l or l.strip() == "location": return _val(g("current_location"))
    if l.strip() == "state" or l.strip() == "country": return _val(g(l.strip()))
    if has("salary", "ctc", "compensation"):
        salary = g("expected_salary") if has("expect", "desired") else g("current_salary") or g("expected_salary")
        if salary is not None and has("monthly", "per month"):
            return str(round(float(salary) / 12))
        return _val(salary)
    if has("highest education", "highest qualification", "education qualification"):
        return _val(g("highest_education_qualification"))
    if has("non-compete", "non compete", "noncompete", "bond", "notice buyout", "buyout terms"):
        return configured_yn(p, "has_non_compete_or_bond")
    if has("immediate joiner", "immediate joining", "immediate start"):
        return configured_yn(p, "immediate_joiner")
    if has("notice", "join"): return _val(g("notice_period_days"))
    if has("drug test", "drug screening"):
        return configured_yn(p, "willing_to_take_drug_test")
    if has("driver's license", "drivers license", "driver license", "driving license", "driver's licence"):
        return configured_yn(p, "has_valid_drivers_license")
    if has("year") and has("experience", "testing", "test", "qa", "quality assurance", "relevant", "supervisory", "senior quality"):
        if has("automation"):
            return _val(g("automation_testing_years"))
        if has("manual"):
            return _val(g("manual_testing_years"))
        if has("supervisory", "senior quality"):
            return _val(g("other_experience_years"))
        if has("unrelated", "irrelevant"):
            return _val(g("other_experience_years"))
        if has("qa", "testing", "test", "relevant", "quality assurance"):
            return _val(g("qa_testing_years"))
        if has("total", "overall") and g("total_years_experience") is not None:
            return _val(g("total_years_experience"))
        for skill, y in (g("skills_years") or {}).items():
            if skill.lower() in l:
                return _val(y)
        title = ((job or {}).get("title") or "").lower()
        generic_experience = re.search(
            r"\b(?:years? of experience|years? experience|overall experience|total experience)\b",
            l,
        )
        if generic_experience and re.search(r"\bqa\b|quality assurance|\btest(?:ing)?\b", title):
            return _val(g("qa_testing_years"))
        return _val(g("other_experience_years"))
    if has("sponsor"): return configured_yn(p, "requires_sponsorship")
    if has("authorized", "authorised", "legally", "eligible to work", "right to work"):
        return configured_yn(p, "work_authorized")
    if has("specified job location", "ok with the job location", "okay with the job location"):
        return configured_yn(p, "ok_with_job_location")
    if has("relocate"): return configured_yn(p, "willing_to_relocate")
    if has("remote", "hybrid", "on-site", "onsite"): return configured_yn(p, "open_to_remote")
    if has("shift"): return configured_yn(p, "flexible_shifts")
    if has("degree") and not has("bachelor"):
        return _val(g("highest_education_qualification"))
    if has("bachelor"): return configured_yn(p, "bachelors_degree")
    if has("travel"): return configured_yn(p, "willing_to_travel")
    if has("previously worked", "worked at this company", "worked for this company"):
        return configured_yn(p, "previously_worked_here")
    if has("employee referral", "referral name", "referred by", "employee referrer"):
        return _val(g("employee_referral"))
    if has("how did you hear", "how did you find", "where did you hear", "source of"):
        return _val(g("how_heard_about_position"))
    if has("relative", "referral"): return configured_yn(p, "has_relatives_or_referrals")
    if has("gender"): return _val(g("gender")) if g("gender") else "__decline__"
    if has("gender", "race", "ethnic", "veteran", "disability", "pronoun"): return "__decline__"
    if has("designation"): return _val(g("current_designation"))
    if has("current title", "job title", "headline"): return _val(g("current_title"))
    if has("current company", "current employer"): return _val(g("current_company"))
    if has("current tenure", "tenure with current", "time with current employer"):
        return _val(g("current_tenure"))
    if has("please enter your"):
        return _val(g("generic_enter_your_answer"))
    return None


def pick_index(options, ans):
    if ans is None or not options:
        return None
    if ans == "__decline__":  # EEO questions: choose "prefer not to say" style option if present
        for i, o in enumerate(options):
            if any(k in o.lower() for k in ("decline", "prefer not", "do not wish", "not to say", "don't wish", "not want")):
                return i
        return None
    a = ans.lower().strip()
    norm = [o.lower().strip() for o in options]
    if a in norm:
        return norm.index(a)
    for i, o in enumerate(norm):
        if o and (a in o or o in a):
            return i
    target_text = numeric(ans)
    if target_text is not None:
        target = float(target_text)
        for i, option in enumerate(norm):
            span = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)", option)
            if span and float(span.group(1)) <= target <= float(span.group(2)):
                return i
            lower_bound = re.search(r"(\d+(?:\.\d+)?)\s*\+", option)
            if lower_bound and target >= float(lower_bound.group(1)):
                return i
            upper_bound = re.search(r"(?:less than|under|below|<)\s*(\d+(?:\.\d+)?)", option)
            if upper_bound and target < float(upper_bound.group(1)):
                return i
            lower_bound = re.search(r"(?:more than|over|above|at least|>=)\s*(\d+(?:\.\d+)?)", option)
            if lower_bound and target >= float(lower_bound.group(1)):
                return i
    return None


def numeric(s):
    m = re.search(r"\d+(?:\.\d+)?", str(s))
    return m.group(0) if m else None


def form_action(label):
    text = clean(label).casefold()
    if re.search(r"\bsubmit\b|\bsend application\b", text):
        return "submit"
    if re.search(r"\b(review|preview)\b", text):
        return "review"
    if re.search(r"\b(next|continue)\b", text):
        return "next"
    if re.fullmatch(r"save(?: application| draft)?", text):
        return "save"
    return None


async def button_label(button):
    return clean(
        await button.get_attribute("aria-label")
        or await button.get_attribute("title")
        or await button.inner_text()
    )


async def find_form_action(modal, kind):
    controls = modal.locator("button, [role='button'], a[role='button']")
    disabled = None
    for i in range(await controls.count()):
        control = controls.nth(i)
        if not await control.is_visible() or form_action(await button_label(control)) != kind:
            continue
        enabled = await control.is_enabled()
        aria_disabled = await control.get_attribute("aria-disabled")
        if enabled and aria_disabled != "true":
            return control, True
        if disabled is None:
            disabled = control
    return disabled, False


def decide(label, options, profile, job, use_ai=True):
    ans = rule_answer(label, profile, job)
    if options:
        normalized_label = label.casefold()
        if "notice" in normalized_label or "join" in normalized_label:
            preference = profile.get("notice_period_dropdown")
            if preference and pick_index(options, str(preference)) is not None:
                return options[pick_index(options, str(preference))]
        if "preferred" in normalized_label and "location" in normalized_label:
            preferences = profile.get("preferred_work_locations") or []
            if not isinstance(preferences, list):
                preferences = [preferences]
            for preference in preferences:
                index = pick_index(options, str(preference))
                if index is not None:
                    return options[index]
    explicit_only = any(term in label.lower() for term in (
        "sponsor", "authorized", "authorised", "legally", "eligible to work",
        "right to work", "relocate", "remote", "hybrid", "on-site", "onsite",
        "shift", "bachelor", "degree", "drug test", "drug screening",
        "license", "licence", "certif", "gender", "race", "ethnic", "veteran",
        "disability", "pronoun", "citizenship", "salary", "compensation",
        "notice", "city", "address", "postal", "zip", "country", "state",
        "location", "date of birth", "birth date", "dob", "marital status",
        "relative", "referral", "non-compete", "non compete", "noncompete",
        "bond", "buyout", "immediate joiner", "travel", "previously worked",
        "designation", "tenure",
        "first name", "last name", "full name", "email", "phone", "mobile",
        "linkedin", "github", "website", "current company", "current employer",
        "current title", "job title", "headline",
    ))
    if ans == "__decline__":
        idx = pick_index(options, ans) if options else None
        return options[idx] if idx is not None else None
    if options:
        if pick_index(options, ans) is None:
            if explicit_only:
                return None
            ans = ai.answer(profile, label, options, job) if use_ai else None
    elif ans is None and explicit_only:
        return None
    elif ans is None and use_ai:
        ans = ai.answer(profile, label, None, job)
    return ans


async def label_of(el):
    return clean(await el.evaluate("""el=>{let t='';const id=el.id;
        const labelledby=el.getAttribute('aria-labelledby');
        if(labelledby) t=labelledby.split(/\\s+/).map(x=>document.getElementById(x)?.innerText||'').join(' ');
        if(!t&&id){const l=document.querySelector('label[for="'+CSS.escape(id)+'"]'); if(l) t=l.innerText;}
        if(!t&&el.labels?.length) t=[...el.labels].map(l=>l.innerText).join(' ');
        if(!t) t=el.getAttribute('aria-label')||el.getAttribute('placeholder')||el.getAttribute('title')||'';
        if(!t){const c=el.closest('[data-test-form-element],.fb-dash-form-element,.jobs-easy-apply-form-element,[class*="formElement"]'); if(c) t=c.innerText;}
        if(!t) t=el.getAttribute('name')||'';
        return t;}"""))


async def upload_resume(page, modal, resume_path):
    resume = Path(resume_path)
    if not resume.is_file():
        raise FileNotFoundError(f"Configured resume not found: {resume}")

    files = page.locator("input[type=file]")
    file_count = await files.count()
    for i in range(file_count):
        candidate = files.nth(i)
        label = (await label_of(candidate)).lower()
        if re.search(r"cover letter|portfolio", label):
            continue
        if not re.search(r"resume|curriculum vitae|\bcv\b", label) and file_count != 1:
            continue
        if await candidate.evaluate("(el)=>Boolean(el.files && el.files.length)"):
            return None
        try:
            await candidate.set_input_files(str(resume))
            return None
        except Exception as e:
            return f"Resume upload failed: {type(e).__name__}: {str(e)[:100]}"

    modal_text = clean(await modal.inner_text()).casefold()
    if resume.name.casefold() in modal_text or await modal.locator(
        "[class*='document-upload'][class*='selected']"
    ).count():
        return None

    button = modal.get_by_role("button", name=re.compile(r"\b(upload|select|browse)\b.*\bresume\b", re.I))
    if await button.count() == 0:
        return "Resume upload failed: no resume file input or upload button found"
    try:
        async with page.expect_file_chooser(timeout=5000) as chooser_info:
            await button.first.click(timeout=5000)
        chooser = await chooser_info.value
        await chooser.set_files(str(resume))
        return None
    except PlaywrightTimeoutError:
        return "Resume upload failed: Upload resume did not open a file chooser"
    except Exception as e:
        return f"Resume upload failed: {type(e).__name__}: {str(e)[:100]}"


async def fill_modal(page, modal, profile, job, resume_path, use_ai=True):
    """Fill everything visible in the current step. Returns labels we could not answer."""
    missing = []
    await delete_application_sections(page, modal)

    # LinkedIn may create its file input only after its Upload resume button is clicked.
    if await page.locator("input[type=file]").count() or re.search(
        r"\bresume\b|curriculum vitae|\bcv\b", clean(await modal.inner_text()), re.I
    ):
        upload_issue = await upload_resume(page, modal, resume_path)
        if upload_issue:
            missing.append(upload_issue)

    # LinkedIn often renders radio questions without fieldsets, so group by native radio name.
    radio_groups = {}
    group_selector = (
        'fieldset,[role="radiogroup"],[data-test-form-element],'
        '.fb-dash-form-element,.jobs-easy-apply-form-element,[class*="formElement"]'
    )
    for radio in await modal.locator("input[type=radio]").all():
        key = await radio.evaluate("""(el, selector) => {
            if (el.name) return `name:${el.name}`;
            const group = el.closest(selector);
            return `container:${group?.id || group?.innerText || el.id || el.value}`;
        }""", group_selector)
        radio_groups.setdefault(key, []).append(radio)

    for group in radio_groups.values():
        checked = False
        for radio in group:
            if await radio.is_checked():
                checked = True
                break
        if checked:
            continue
        opts = []
        for radio in group:
            option = await radio.evaluate("""el => {
                const clean = text => (text || '').replace(/\\s+/g, ' ').trim();
                for (let node = el.parentElement, depth = 0; node && depth < 6; node = node.parentElement, depth++) {
                    if (node.querySelectorAll('input[type="radio"]').length === 1) {
                        const text = clean(node.innerText);
                        if (text) return text;
                    }
                }
                return el.getAttribute('aria-label') || el.value || '';
            }""")
            opts.append(clean(option))
        texts = await group[0].evaluate("""el => {
            const fieldset = el.closest('fieldset');
            const legend = fieldset?.querySelector('legend');
            if (legend) return [legend.innerText];
            const texts = [];
            for (let node = el, depth = 0; node && depth < 10; node = node.parentElement, depth++) {
                texts.push(node.innerText || '');
            }
            return texts;
        }""")
        raw_label = next((text for text in texts if radio_question_text(text, opts)), "")
        label = radio_question_text(raw_label, opts)
        required = label_is_required(raw_label)
        for radio in group:
            if await control_is_required(radio):
                required = True
                break
        yes_option = next((i for i, option in enumerate(opts) if re.search(r"\byes\b", option, re.I)), None)
        no_option = next((i for i, option in enumerate(opts) if re.search(r"\bno\b", option, re.I)), None)
        yes_no = yes_option is not None and no_option is not None
        if not required and not yes_no:
            continue
        print(f"   [form] Radio question={label!r}, options={opts!r}")
        if label.casefold() in ("yes", "no") and not yes_no:
            print("   [form] Could not identify the radio question; skipping this application.")
            missing.append(label)
            continue
        idx = pick_index(opts, decide(label, opts, profile, job, use_ai))
        if idx is None and yes_no:
            idx = yes_option
        if idx is None:
            missing.append(label)
            continue
        radio = group[idx]
        option_container = radio.locator(
            "xpath=ancestor::*[.//input[@type='radio'] and normalize-space(.)!=''][1]"
        )
        if await option_container.count() and await option_container.first.is_visible():
            await option_container.first.scroll_into_view_if_needed(timeout=5000)
            await option_container.first.click(timeout=5000)
        else:
            await radio.evaluate(
                "(el) => { el.scrollIntoView({block: 'center', inline: 'nearest'}); el.click(); }"
            )
        if not await radio.is_checked():
            await radio.evaluate("(el) => el.click()")
        if await radio.is_checked():
            print(f"   [form] Selected {opts[idx]!r} for {label!r}")
        else:
            missing.append(label)

    # dropdowns
    for sel in await modal.locator("select").all():
        cur = (await sel.input_value() or "").strip().lower()
        if cur and not cur.startswith("select"):
            continue
        label = await label_of(sel)
        if not await control_is_required(sel, label):
            continue
        opts = [clean(o) for o in await sel.locator("option").all_inner_texts()]
        opts = [o for o in opts if o and not o.lower().startswith("select")]
        idx = pick_index(opts, decide(label, opts, profile, job, use_ai))
        if idx is None:
            missing.append(label)
        else:
            await sel.select_option(label=opts[idx])

    # text, number, textarea
    sel_txt = ("input:not([type=radio]):not([type=checkbox]):not([type=file]):not([type=hidden])"
               ":not([type=submit]):not([type=button]), textarea")
    for el in await modal.locator(sel_txt).all():
        if not await el.is_visible() or (await el.input_value()).strip():
            continue
        label = await label_of(el)
        if not await control_is_required(el, label):
            continue
        ans = decide(label, None, profile, job, use_ai)
        if ans is None:
            missing.append(label)
            continue
        if (await el.get_attribute("type")) == "number" or re.search(r"how many|years", label.lower()):
            ans = numeric(ans) or ans
        await el.fill(str(ans))
        if await el.get_attribute("aria-autocomplete") or (await el.get_attribute("role")) == "combobox":
            await page.wait_for_timeout(1200)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")

    # Check standalone declarations/consents and any other single-checkbox field.
    for cb in await modal.locator("input[type=checkbox]").all():
        label = (await label_of(cb)).lower()
        checkbox_info = await cb.evaluate("""el => {
                const clean = text => (text || '').replace(/\\s+/g, ' ').trim();
                const group = el.closest('fieldset,[role="group"],[data-test-form-element],.fb-dash-form-element,.jobs-easy-apply-form-element,[class*="formElement"]');
                const groupCount = group ? group.querySelectorAll('input[type="checkbox"]').length : 1;
                const sameNameCount = el.name
                    ? [...document.querySelectorAll('input[type="checkbox"]')].filter(other => other.name === el.name).length
                    : 1;
                let nearby = '';
                for (let node = el.parentElement, depth = 0; node && depth < 6; node = node.parentElement, depth++) {
                    if (node.querySelectorAll('input[type="checkbox"]').length !== 1) continue;
                    nearby = clean(node.innerText);
                    break;
                }
                return {single: groupCount <= 1 && sameNameCount <= 1, nearby};
            }""")
        label = f"{label} {checkbox_info['nearby']}".lower()
        should_check = checkbox_info["single"] or re.search(
            r"\bconfirmed\b|\bconsent\b|agree|terms|acknowledge|certify|confirm|declare",
            label,
        )
        if should_check and not await cb.is_checked():
            await cb.evaluate("(el) => el.click()")
            if not await cb.is_checked():
                raise RuntimeError(f"Could not check application checkbox: {clean(label)[:100]}")
            print(f"   [form] Checked application checkbox: {clean(label)[:80]}")
    return missing


async def step_errors(modal):
    errs = modal.locator(".artdeco-inline-feedback--error, [data-test-form-element-error-messages]")
    out = []
    for e in await errs.all():
        t = clean(await e.inner_text())
        if t:
            out.append(t)
    return out


async def set_follow_company(modal, should_follow):
    for checkbox in await modal.locator("input[type=checkbox]").all():
        checkbox_id = (await checkbox.get_attribute("id") or "").lower()
        label = (await label_of(checkbox)).lower()
        if not re.search(r"\bfollow\b", label):
            nearby_text = await checkbox.evaluate("""el => {
                const clean = text => (text || '').replace(/\\s+/g, ' ').trim();
                for (let node = el.parentElement, depth = 0; node && depth < 6; node = node.parentElement, depth++) {
                    if (node.querySelectorAll('input[type="checkbox"]').length !== 1) continue;
                    const text = clean(node.innerText);
                    if (/\\bfollow\\b/i.test(text)) return text;
                }
                return '';
            }""")
            label = f"{label} {nearby_text}".lower()
        if "follow-company-checkbox" not in checkbox_id and not re.search(r"\bfollow\b", label):
            continue
        if await checkbox.is_checked() != should_follow:
            await checkbox.evaluate("(el) => el.click()")
        if await checkbox.is_checked() != should_follow:
            action = "check" if should_follow else "uncheck"
            raise RuntimeError(f"Could not {action} the Follow company checkbox")
        if should_follow:
            print("   [form] Checked 'I follow...' checkbox")
async def visible_action(locator):
    disabled_action = None
    for i in range(await locator.count()):
        action = locator.nth(i)
        if not await action.is_visible():
            continue
        enabled = await action.is_enabled()
        aria_disabled = await action.get_attribute("aria-disabled")
        if enabled and aria_disabled != "true":
            return action, True
        if disabled_action is None:
            disabled_action = action
    return disabled_action, False


async def discard(page):
    prompt = page.get_by_text(re.compile(r"^\s*Save this application\?\s*$", re.I))
    discard_buttons = page.get_by_role("button", name=re.compile(r"^\s*Discard\s*$", re.I))
    if await discard_buttons.count() and await discard_buttons.last.is_visible():
        await discard_buttons.last.click(timeout=3000)
        try:
            await prompt.wait_for(state="hidden", timeout=5000)
        except PlaywrightTimeoutError:
            print("   [warning] LinkedIn's Save this application prompt did not close after Discard")
        return

    modal = await find_easy_apply_modal(page, timeout=1000)
    dismiss = (
        modal.get_by_role("button", name=re.compile(r"^Dismiss$", re.I))
        if modal is not None else page.get_by_role("button", name=re.compile(r"^Dismiss$", re.I))
    )
    if await dismiss.count():
        try:
            await dismiss.first.click(timeout=3000)
        except PlaywrightTimeoutError:
            await page.keyboard.press("Escape")
    else:
        await page.keyboard.press("Escape")

    try:
        await discard_buttons.last.wait_for(state="visible", timeout=3000)
    except PlaywrightTimeoutError:
        return
    await discard_buttons.last.click(timeout=3000)
    try:
        await prompt.wait_for(state="hidden", timeout=5000)
    except PlaywrightTimeoutError:
        print("   [warning] LinkedIn's Save this application prompt did not close after Discard")


APPLY_SEL = ("button.jobs-apply-button, a.jobs-apply-button, button[aria-label*='Easy Apply' i], "
             "a[aria-label*='Easy Apply' i], [role='button'][aria-label*='Easy Apply' i]")
MODAL_SEL = "div.jobs-easy-apply-modal, div[role='dialog'], div[class*='modal']"


async def find_apply_button(page, timeout=9000):
    names = re.compile(r"^\s*(?:Easy Apply(?: to this job)?|Continue)\s*$", re.I)
    candidates = (
        page.locator(APPLY_SEL),
        page.get_by_role("button", name=names),
        page.get_by_role("link", name=names),
    )
    deadline = asyncio.get_running_loop().time() + timeout / 1000
    while True:
        for locator in candidates:
            for i in range(await locator.count()):
                candidate = locator.nth(i)
                if await candidate.is_visible() and names.fullmatch(await button_label(candidate)):
                    return candidate
        if asyncio.get_running_loop().time() >= deadline:
            break
        await page.wait_for_timeout(100)
    return None


async def find_easy_apply_modal(page, timeout=8000):
    candidates = page.locator(MODAL_SEL).filter(has_text=re.compile(r"\bApply to\b", re.I))
    headers = page.get_by_text(re.compile(r"^\s*Apply to\b", re.I))
    deadline = asyncio.get_running_loop().time() + timeout / 1000
    while True:
        for i in range(await candidates.count()):
            candidate = candidates.nth(i)
            if not await candidate.is_visible():
                continue
            has_action = False
            for kind in ("next", "review", "submit", "save"):
                action, _ = await find_form_action(candidate, kind)
                if action is not None:
                    has_action = True
                    break
            if has_action:
                return candidate
        for i in range(await headers.count()):
            header = headers.nth(i)
            if not await header.is_visible():
                continue
            candidate = header
            for _ in range(12):
                if await candidate.count() == 0:
                    break
                if await candidate.is_visible():
                    text = clean(await candidate.inner_text())
                    if re.search(r"^\s*Apply to\b", text, re.I):
                        for kind in ("next", "review", "submit", "save"):
                            action, _ = await find_form_action(candidate, kind)
                            if action is not None:
                                return candidate
                candidate = candidate.locator("xpath=..")
        if asyncio.get_running_loop().time() >= deadline:
            return None
        await page.wait_for_timeout(100)


async def click_continue_interstitial(page):
    dialogs = page.locator("div[role='dialog'], div[class*='modal']")
    for i in range(await dialogs.count()):
        dialog = dialogs.nth(i)
        if not await dialog.is_visible():
            continue
        if re.search(r"\bApply to\b", clean(await dialog.inner_text()), re.I):
            continue
        button = dialog.get_by_role("button", name=re.compile(r"^\s*Continue\s*$", re.I))
        if await button.count() and await button.first.is_visible() and await button.first.is_enabled():
            await button.first.click(timeout=5000)
            print("   Clicked Continue in the pre-application dialog.")
            return True
    return False


async def debug_snapshot(page, job, tag, save_screenshot=True):
    """Save a screenshot and list visible buttons, so selectors can be fixed from real output."""
    from pathlib import Path
    Path("data/debug").mkdir(parents=True, exist_ok=True)
    f = f"data/debug/{job['id']}_{tag}.png"
    if save_screenshot:
        try:
            await page.screenshot(path=f)
        except Exception:
            f = "(screenshot failed)"
    else:
        f = "(screenshot disabled)"
    try:
        labels = await page.eval_on_selector_all(
            "button, a[role=button], a[aria-label]",
            "els=>els.filter(e=>e.offsetParent).map(e=>(e.getAttribute('aria-label')||e.innerText||'').trim().slice(0,60)).filter(Boolean).slice(0,30)")
    except Exception:
        labels = []
    print(f"   [debug] screenshot: {f}\n   [debug] visible buttons: {labels}")


async def easy_apply(
    page,
    job,
    profile,
    cfg,
    resume_path,
    dry_run=False,
    debug_screenshots=True,
    follow_company=True,
):
    """Returns (status, reason). status: applied | dry_run | skipped | failed | already_applied | external."""
    btn = await find_apply_button(page)
    if btn is None:
        if await page.locator("text=/^\\s*Applied\\s*$/, text=/See application status/i").count():
            return "already_applied", "LinkedIn shows this job as applied"
        await debug_snapshot(page, job, "no-easy-apply", debug_screenshots)
        return "external", "No Easy Apply button found on the job page"

    await btn.scroll_into_view_if_needed()
    await btn.click(timeout=5000)
    print(f"   Clicked {await button_label(btn)}.")
    await pause(cfg)
    if await click_continue_interstitial(page):
        await pause(cfg)
    modal = await find_easy_apply_modal(page)
    if modal is None:
        if "/apply" in page.url:  # full-page apply flow instead of a pop-up
            modal = page.locator("main, body").first
        else:
            await debug_snapshot(page, job, "no-dialog", debug_screenshots)
            return "failed", "Easy Apply dialog did not open"
    print("   Easy Apply form detected.")

    for _ in range(cfg["limits"]["max_form_steps"]):
        current_modal = await find_easy_apply_modal(page, timeout=2000)
        if current_modal is None:
            await debug_snapshot(page, job, "form-not-found", debug_screenshots)
            await discard(page)
            return "failed", "Easy Apply form was not found after changing steps"
        modal = current_modal
        missing = await fill_modal(page, modal, profile, job, resume_path)
        if follow_company:
            await set_follow_company(modal, True)
        await pause(cfg)
        upload_issue = next((item for item in missing if item.startswith("Resume upload")), None)
        if upload_issue:
            await discard(page)
            return "skipped", upload_issue
        if missing:
            await discard(page)
            return "skipped", "Unanswerable form field: " + "; ".join(missing[:3])[:200]

        submit, submit_enabled = await find_form_action(modal, "submit")
        review, review_enabled = await find_form_action(modal, "review")
        nxt, next_enabled = await find_form_action(modal, "next")
        save, save_enabled = await find_form_action(modal, "save")

        if submit is not None:
            if not submit_enabled:
                await discard(page)
                return "failed", "Submit application button is disabled"
            await submit.scroll_into_view_if_needed(timeout=5000)
            if dry_run:
                in_view = await submit.evaluate(
                    """el=>{const r=el.getBoundingClientRect(),v=document.documentElement;
                    return r.top>=0&&r.left>=0&&r.bottom<=v.clientHeight&&r.right<=v.clientWidth;}"""
                )
                print(f"   [dry-run] Submit button scrolled into view: {in_view}")
                await discard(page)
                return "dry_run", "Reached submit step; scrolled into view but not clicked (dry run)"
            await submit.click()
            try:
                await page.wait_for_selector("text=/application (was )?sent|Application submitted/i", timeout=10000)
            except Exception:
                return "failed", "Submit clicked but no confirmation seen"
            try:
                await page.locator("button[aria-label='Dismiss']").first.click(timeout=3000)
            except Exception:
                pass
            return "applied", ""

        if review is not None and review_enabled:
            go, action_name = review, "Review/Preview"
        elif nxt is not None and next_enabled:
            go, action_name = nxt, "Next"
        elif save is not None and save_enabled:
            if dry_run:
                await discard(page)
                return "dry_run", "Reached Save step; not clicked (dry run)"
            go, action_name = save, "Save"
        else:
            blocked = review or nxt or save
            blocked_name = "Review/Preview" if review is not None else "Next" if nxt is not None else "Save"
            if blocked is not None:
                errors = await step_errors(modal)
                details = "; ".join(errors[:2]) or ", ".join(missing[:2])
                reason = f"{blocked_name} button is disabled"
                if details:
                    reason += f": {details}"
                await discard(page)
                return "skipped", reason
            await debug_snapshot(page, job, "no-form-action", debug_screenshots)
            try:
                scoped = await modal.locator("button, [role='button'], a[role='button']").evaluate_all(
                    """els=>els.filter(e=>e.offsetParent).map(e=>({
                      label:(e.getAttribute('aria-label')||e.title||e.innerText||'').trim(),
                      disabled:e.disabled, ariaDisabled:e.getAttribute('aria-disabled'),
                      role:e.getAttribute('role'), tag:e.tagName
                    }))"""
                )
            except Exception:
                scoped = []
            print(f"   [debug] form-scoped buttons: {scoped[:20]}")
            for kind in ("next", "review", "submit", "save"):
                found, enabled = await find_form_action(modal, kind)
                label = await button_label(found) if found is not None else None
                print(f"   [debug] action {kind}: label={label!r}, enabled={enabled}")
            await discard(page)
            return "failed", "No supported form action button found"
        previous_step = clean(await modal.inner_text())
        try:
            await go.scroll_into_view_if_needed(timeout=5000)
            await go.click(timeout=5000)
        except Exception as e:
            await discard(page)
            detail = str(e).splitlines()[0][:120]
            return "failed", f"Could not click {action_name}: {type(e).__name__}: {detail}"
        await pause(cfg)

        errs = await step_errors(modal)
        if not errs and clean(await modal.inner_text()) == previous_step:
            await debug_snapshot(page, job, "no-form-advance", debug_screenshots)
            await discard(page)
            return "failed", f"{action_name} was clicked, but the form did not advance"
        if errs:  # one retry with AI-forced answers, then give up cleanly
            await fill_modal(page, modal, profile, job, resume_path, use_ai=True)
            await pause(cfg)
            if await step_errors(modal):
                reason = "Unanswerable required field: " + "; ".join(missing or errs)[:200]
                await discard(page)
                return "skipped", reason
    await discard(page)
    return "failed", "Too many form steps"
