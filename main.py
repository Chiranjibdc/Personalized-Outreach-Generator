import os
import re
from typing import Dict, Iterable, Optional

import requests
import streamlit as st
import streamlit.components.v1 as components
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
OFFERINGS = [
    "Contact Centre Transformation",
    "Cybersecurity",
    "AMLens",
    "Digital Interactive",
    "OSS",
]
TONES = ["Formal", "Conversational", "Direct"]
TAB_CONFIG = {
    "linkedin_dm": {
        "label": "LinkedIn DM",
        "button": "Regenerate LinkedIn DM",
        "instructions": (
            "Create 2 LinkedIn DM variants. Each variant must be under 300 characters. "
            "No hashtags. Make each variant specific, concise, and natural."
        ),
    },
    "cold_email": {
        "label": "Cold Email",
        "button": "Regenerate Cold Email",
        "instructions": (
            "Create a cold email with a subject line and body. The body must be 100-150 words "
            "with a clear CTA. Avoid generic hype."
        ),
    },
    "call_script": {
        "label": "Call Script",
        "button": "Regenerate Call Script",
        "instructions": (
            "Create a call script with an opener, 2-3 discovery questions, and one objection-handle line. "
            "Make it useful for an inside sales rep."
        ),
    },
}


st.set_page_config(
    page_title="Personalized Outreach Generator",
    layout="wide",
    initial_sidebar_state="expanded",
)


st.markdown(
    """
    <style>
    .main .block-container { padding-top: 1.4rem; max-width: 1180px; }
    [data-testid="stSidebar"] { border-right: 1px solid #dde3ea; }
    .stTabs [data-baseweb="tab-list"] { gap: .35rem; }
    .stTabs [data-baseweb="tab"] {
        border: 1px solid #dde3ea;
        border-radius: 8px 8px 0 0;
        padding: .55rem .9rem;
        background: #f7f9fc;
    }
    .stTabs [aria-selected="true"] { background: #ffffff; border-bottom-color: #ffffff; }
    .output-card {
        border: 1px solid #dde3ea;
        border-radius: 8px;
        padding: 1rem;
        background: #ffffff;
        margin-top: .8rem;
    }
    .small-muted { color: #627084; font-size: .9rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_state() -> None:
    defaults = {
        "linkedin_url": "",
        "full_name": "",
        "job_title": "",
        "company_name": "",
        "bio": "",
        "recent_activity": "",
        "company_news": "",
        "pain_points": "",
        "sender_name": "",
        "sender_company": "HGS",
        "offering": OFFERINGS[0],
        "tone": TONES[1],
        "scrape_attempted": False,
        "scrape_succeeded": False,
        "scrape_message": "",
        "linkedin_dm": "",
        "cold_email": "",
        "call_script": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def get_secret(name: str) -> Optional[str]:
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def get_openai_client() -> OpenAI:
    api_key = get_secret("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OpenAI API key missing. Add OPENAI_API_KEY to Streamlit secrets or your environment.")
    return OpenAI(api_key=api_key)


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def scrape_linkedin_profile(url: str) -> Dict[str, str]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    response = requests.get(url, headers=headers, timeout=12)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = clean_text(soup.get_text(" "))
    if response.status_code in {401, 403, 429} or "authwall" in response.url.lower():
        raise RuntimeError("LinkedIn blocked the request.")
    if "sign in" in page_text.lower() and "linkedin" in page_text.lower():
        raise RuntimeError("LinkedIn returned an authentication wall.")

    title = clean_text(
        (soup.find("meta", property="og:title") or {}).get("content", "")
        or (soup.title.string if soup.title else "")
    )
    description = clean_text(
        (soup.find("meta", property="og:description") or {}).get("content", "")
        or (soup.find("meta", attrs={"name": "description"}) or {}).get("content", "")
    )

    name = title.split("|")[0].split("-")[0].strip()
    title_company = ""
    if " - " in title:
        title_company = title.split(" - ", 1)[1].split("|")[0].strip()

    company = ""
    job_title = title_company
    if " at " in title_company:
        job_title, company = [part.strip() for part in title_company.split(" at ", 1)]

    if not name and not description:
        raise RuntimeError("No usable profile details found.")

    return {
        "full_name": name,
        "job_title": job_title,
        "company_name": company,
        "bio": description,
        "recent_activity": "",
    }


def profile_context() -> Dict[str, str]:
    keys = [
        "linkedin_url",
        "full_name",
        "job_title",
        "company_name",
        "bio",
        "recent_activity",
        "company_news",
        "pain_points",
        "sender_name",
        "sender_company",
        "offering",
        "tone",
    ]
    return {key: st.session_state.get(key, "") for key in keys}


def context_block() -> str:
    ctx = profile_context()
    return "\n".join(
        [
            f"LinkedIn URL: {ctx['linkedin_url']}",
            f"Prospect name: {ctx['full_name']}",
            f"Prospect title: {ctx['job_title']}",
            f"Prospect company: {ctx['company_name']}",
            f"Bio/About: {ctx['bio']}",
            f"Recent activity/posts: {ctx['recent_activity']}",
            f"Company recent news: {ctx['company_news']}",
            f"Likely pain points: {ctx['pain_points']}",
            f"Sender name: {ctx['sender_name']}",
            f"Sender company: {ctx['sender_company']}",
            f"Offering: {ctx['offering']}",
            f"Tone: {ctx['tone']}",
        ]
    )


def stream_openai_text(prompt: str, use_web_search: bool = False) -> Iterable[str]:
    client = get_openai_client()
    tools = [{"type": "web_search_preview"}] if use_web_search else None
    args = {
        "model": DEFAULT_MODEL,
        "input": prompt,
        "stream": True,
    }
    if tools:
        args["tools"] = tools

    try:
        stream = client.responses.create(**args)
    except Exception:
        if not use_web_search:
            raise
        args.pop("tools", None)
        stream = client.responses.create(**args)

    for event in stream:
        if getattr(event, "type", "") == "response.output_text.delta":
            yield event.delta


def complete_openai_text(prompt: str, use_web_search: bool = False) -> str:
    chunks = []
    for chunk in stream_openai_text(prompt, use_web_search=use_web_search):
        chunks.append(chunk)
    return "".join(chunks).strip()


def build_generation_prompt(tab_key: str) -> str:
    return f"""
You are a senior B2B inside-sales copywriter writing for HGS.

Use the full context below to create a personalized outreach asset. Be specific, practical,
and grounded in the prospect's role, company context, recent news, and likely business pains.

Output requirements:
{TAB_CONFIG[tab_key]["instructions"]}

Context:
{context_block()}
""".strip()


def build_news_prompt() -> str:
    company = st.session_state.get("company_name", "").strip()
    return f"""
Find concise recent company news for {company}. Prioritize 2026 coverage, recent launches,
partnerships, financial results, leadership changes, expansions, or operational updates.

Return 4-6 bullets with dates or source names when available. Keep it useful for sales outreach.
If there is limited public news, say so and provide cautious, non-invented context.
""".strip()


def build_pain_points_prompt() -> str:
    return f"""
Infer likely pain points for this prospect and company. Reason from the role, company, industry clues,
recent news, and HGS offering. Do not invent precise facts. Return 4-6 concise bullets that a sales rep
could use for personalization.

Context:
{context_block()}
""".strip()


def generate_tab(tab_key: str) -> None:
    with st.spinner(f"Generating {TAB_CONFIG[tab_key]['label']}..."):
        try:
            st.session_state[tab_key] = complete_openai_text(build_generation_prompt(tab_key))
        except Exception as exc:
            st.toast(f"API error: {exc}")


def copy_button(text: str, key: str) -> None:
    safe_text = text.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
    components.html(
        f"""
        <button id="{key}" style="
            border:1px solid #c7d0dc;border-radius:8px;background:#fff;color:#203047;
            padding:8px 11px;cursor:pointer;font:14px system-ui;">
            Copy
        </button>
        <span id="{key}-status" style="margin-left:8px;color:#627084;font:13px system-ui;"></span>
        <script>
        const btn = document.getElementById("{key}");
        const status = document.getElementById("{key}-status");
        btn.onclick = async () => {{
          await navigator.clipboard.writeText(`{safe_text}`);
          status.innerText = "Copied";
          setTimeout(() => status.innerText = "", 1600);
        }};
        </script>
        """,
        height=42,
    )


init_state()

st.title("Personalized Outreach Generator")
st.caption("Build role-aware LinkedIn DMs, cold emails, and call scripts from prospect and company context.")

with st.sidebar:
    st.header("Inputs")
    st.text_input("LinkedIn profile URL", key="linkedin_url", placeholder="https://www.linkedin.com/in/...")

    if st.button("Attempt auto-fetch", use_container_width=True):
        st.session_state.scrape_attempted = True
        st.session_state.scrape_succeeded = False
        try:
            scraped = scrape_linkedin_profile(st.session_state.linkedin_url)
            for field, value in scraped.items():
                if value:
                    st.session_state[field] = value
            st.session_state.scrape_succeeded = True
            st.session_state.scrape_message = "Auto-fetch found some profile details. Review and edit below."
        except Exception:
            st.session_state.scrape_message = "Couldn't auto-fetch — paste profile details manually"

    if st.session_state.scrape_attempted:
        if st.session_state.scrape_succeeded:
            st.success(st.session_state.scrape_message)
        else:
            st.warning(st.session_state.scrape_message)

    st.text_input("Full Name", key="full_name")
    st.text_input("Job Title", key="job_title")
    st.text_input("Company Name", key="company_name")
    st.text_area("Bio/About text", key="bio", height=110)
    st.text_area("Recent activity/posts", key="recent_activity", height=90)

    st.divider()
    st.subheader("Company Context")
    if st.button("Auto-fetch company news", use_container_width=True, disabled=not st.session_state.company_name.strip()):
        with st.spinner("Fetching recent news..."):
            try:
                st.session_state.company_news = complete_openai_text(build_news_prompt(), use_web_search=True)
            except Exception as exc:
                st.toast(f"API error: {exc}")
    st.text_area("Company recent news", key="company_news", height=130)

    if st.button("Auto-fetch pain points", use_container_width=True):
        with st.spinner("Inferring pain points..."):
            try:
                st.session_state.pain_points = complete_openai_text(build_pain_points_prompt(), use_web_search=True)
            except Exception as exc:
                st.toast(f"API error: {exc}")
    st.text_area("Pain points", key="pain_points", height=130)

    st.divider()
    st.subheader("Sender Context")
    st.text_input("Your name", key="sender_name")
    st.text_input("Your company", key="sender_company")
    st.selectbox("Offering", OFFERINGS, key="offering")
    st.selectbox("Tone", TONES, key="tone")


missing_core = not (
    st.session_state.full_name.strip()
    and st.session_state.job_title.strip()
    and st.session_state.company_name.strip()
)

if missing_core:
    st.info("Add at least the prospect name, job title, and company to generate stronger outreach.")

col1, col2 = st.columns([1, 3])
with col1:
    if st.button("Generate all", type="primary", use_container_width=True, disabled=missing_core):
        for key in TAB_CONFIG:
            generate_tab(key)
with col2:
    st.markdown(
        '<div class="small-muted">Each tab can be regenerated independently after you edit the inputs.</div>',
        unsafe_allow_html=True,
    )

tabs = st.tabs([config["label"] for config in TAB_CONFIG.values()])

for tab, tab_key in zip(tabs, TAB_CONFIG.keys()):
    with tab:
        left, right = st.columns([1, 4])
        with left:
            if st.button(TAB_CONFIG[tab_key]["button"], key=f"regen_{tab_key}", use_container_width=True, disabled=missing_core):
                generate_tab(tab_key)
        output = st.session_state.get(tab_key, "")
        if output:
            st.markdown('<div class="output-card">', unsafe_allow_html=True)
            st.code(output, language="markdown")
            copy_button(output, f"copy_{tab_key}")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.write("No output yet.")
