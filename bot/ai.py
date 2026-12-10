"""AI helpers: resume -> profile, and answers for unknown application questions."""
import hashlib, json, os, re
from pathlib import Path
import yaml

CACHE = Path("answers_cache.json")
ANSWER_PROMPT_VERSION = "qa-scenarios-v2"
AI = {"provider": "none", "model": "llama3.2", "url": "http://localhost:11434"}


def configure(cfg):
    AI.update((cfg or {}).get("ai", {}) or {})


def enabled():
    return AI["provider"] == "ollama"


def _ask(system, prompt, max_tokens=900):
    """Free local LLM via Ollama (no API key, no cost). Raises on connection problems."""
    import urllib.request
    body = json.dumps({"model": AI["model"], "system": system, "prompt": prompt, "stream": False,
                       "options": {"num_predict": max_tokens, "temperature": 0.2}}).encode()
    req = urllib.request.Request(AI["url"].rstrip("/") + "/api/generate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())["response"].strip()


def read_resume(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Resume not found: {p}")
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    if ext == ".docx":
        import docx
        return "\n".join(par.text for par in docx.Document(str(p)).paragraphs)
    return p.read_text(errors="ignore")


def heuristic_profile(text):
    """Free, offline extraction with regex. Good for contact details; check the rest in profile.yaml."""
    p = {}
    if m := re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text): p["email"] = m.group(0)
    if m := re.search(r"(\+?\d[\d\s\-()]{8,}\d)", text):
        d = re.sub(r"\D", "", m.group(1)); p["phone"] = d[-10:] if len(d) > 10 else d
    if m := re.search(r"linkedin\.com/in/[\w\-%]+", text, re.I): p["linkedin_url"] = "https://www." + m.group(0)
    if m := re.search(r"github\.com/[\w\-]+", text, re.I): p["github_url"] = "https://" + m.group(0)
    yrs = [int(x) for x in re.findall(r"(\d{1,2})\+?\s*(?:years|yrs)", text, re.I)]
    if yrs: p["total_years_experience"] = max(yrs)
    for line in text.splitlines():
        w = line.strip().split()
        if 2 <= len(w) <= 4 and all(x.replace(".", "").isalpha() for x in w):
            p["full_name"], p["first_name"], p["last_name"] = " ".join(w), w[0], w[-1]
            break
    return p


def extract_profile(resume_path):
    """Resume -> profile.json. Uses regex always; adds a local LLM pass when Ollama is enabled."""
    text = read_resume(resume_path)
    data = heuristic_profile(text)
    if enabled():
        system = "You extract structured data from resumes. Reply with a single JSON object only."
        prompt = f"""Extract these keys from the resume (use null when absent, never invent):
full_name, first_name, last_name, email, phone, city, state, country, zip, linkedin_url,
github_url, website_url, current_title, current_company, total_years_experience (number),
skills_years (object: skill -> estimated years), education (string), summary (2 sentences).

RESUME:
{text[:8000]}"""
        try:
            m = re.search(r"\{.*\}", _ask(system, prompt), re.S)
            data.update({k: v for k, v in json.loads(m.group(0)).items() if v not in (None, "", [], {})})
        except Exception as e:
            print(f"   [ai] LLM extraction failed ({e}); using regex results only.")
    Path("profile.json").write_text(json.dumps(data, indent=2))
    return data


def load_profile(cfg):
    prof = {}
    if Path("profile.json").exists():
        prof.update(json.loads(Path("profile.json").read_text()))
    ov = Path(cfg["files"]["profile_overrides"])
    if ov.exists():
        prof.update({k: v for k, v in (yaml.safe_load(ov.read_text()) or {}).items() if v not in (None, "")})
    if prof.get("first_name") and not prof.get("full_name"):
        prof["full_name"] = f"{prof['first_name']} {prof.get('last_name', '')}".strip()
    return prof


def _cache():
    return json.loads(CACHE.read_text()) if CACHE.exists() else {}


def answer(profile, question, options, job):
    """Answer one form question. Returns a string, or None if unknown / no API key.
    Answers are cached in answers_cache.json so you can review and correct them."""
    profile_hash = hashlib.sha256(
        json.dumps(profile, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    key = "|".join((
        ANSWER_PROMPT_VERSION,
        question.lower().strip(),
        *(options or []),
        job.get("title", ""),
        job.get("company", ""),
        profile_hash,
    ))
    cache = _cache()
    if key in cache:
        return cache[key]
    if not enabled():
        return None
    system = ("You fill in job application forms for the candidate described in PROFILE. "
              "Use only supported facts from the profile. Never guess legal eligibility, education, "
              "licenses, certifications, salary, notice period, demographics, or personal preferences. "
              "Never invent credentials, employers, or numbers, and never choose an option randomly. "
              "Output ONLY the answer text. "
              "If OPTIONS are given, output exactly one option verbatim. For numeric questions output digits only. "
              "Read the entire question carefully. For hypothetical or scenario-based QA/testing questions, "
              "give a practical, concise approach grounded in the candidate's QA profile (requirements, risks, "
              "positive/negative and boundary cases, automation where appropriate, defect reporting, and retesting). "
              "Do not present hypothetical actions as past experience. For open text keep it under 60 words. "
              "If a personal fact cannot be answered from the profile, output UNKNOWN.")
    prompt = (f"PROFILE:\n{json.dumps(profile)}\n\nJOB: {job.get('title')} at {job.get('company')}\n"
              f"QUESTION: {question}\nOPTIONS: {options or 'none (free text)'}")
    try:
        out = _ask(system, prompt, 300).strip().strip('"')
    except Exception as e:  # network / API issue: fall back to skipping
        print(f"   [ai] error: {e}")
        return None
    if not out or out.upper().startswith("UNKNOWN"):
        return None
    cache[key] = out
    CACHE.write_text(json.dumps(cache, indent=2))
    return out
