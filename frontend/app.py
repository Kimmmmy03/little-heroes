import base64
import os
from pathlib import Path

import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
LOGO_URL = "https://cdn-icons-png.flaticon.com/512/2232/2232688.png"

CONDITION_CHIPS = [
    ("🦷  Braces", "braces"),
    ("🦷  Cavities", "cavities"),
    ("🦷  Extraction", "tooth extraction"),
    ("👀  Eye Exam", "eye exam"),
    ("👓  Glasses", "glasses"),
    ("👁️  Myopia", "myopia"),
]

INTEREST_CHIPS = [
    ("🎨  Art", "art, drawing, painting"),
    ("🗺️  Adventure", "adventure, exploration, treasure hunting"),
    ("🦖  Dinosaurs", "dinosaurs, fossils, prehistoric animals"),
    ("🚀  Space", "space, planets, rockets, astronauts"),
    ("⚽  Sports", "soccer, basketball, running"),
    ("🐾  Animals", "animals, pets, wildlife"),
]

# ───────────────── page setup ─────────────────
st.set_page_config(
    page_title="LittleHeroes — Pediatric Storybooks",
    page_icon=LOGO_URL,
    layout="wide",
    initial_sidebar_state="collapsed",
)

_css = (Path(__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{_css}</style>", unsafe_allow_html=True)

# Aurora background (reactbits-style animated gradient blobs)
st.markdown(
    '<div class="aurora"><span></span><span></span><span></span></div>',
    unsafe_allow_html=True,
)

# ───────────────── state ─────────────────
defaults = {
    "child_name": "",
    "child_age": 7,
    "condition_input": "",
    "interests_input": "",
    "output_type": "Text story",
    "last_result": None,
    "last_request": None,
}
for k, v in defaults.items():
    st.session_state.setdefault(k, v)


def _set_chip(field: str, value: str) -> None:
    st.session_state[field] = value


def _check_backend() -> tuple[bool, dict | None]:
    try:
        r = requests.get(f"{BACKEND_URL}/health", timeout=2)
        return r.ok, (r.json() if r.ok else None)
    except requests.exceptions.RequestException:
        return False, None


backend_up, backend_health = _check_backend()

# ───────────────── hero ─────────────────
st.markdown(
    f"""
    <div class="hero">
        <div class="brand-mark">
            <img src="{LOGO_URL}" alt="">
            <span>LITTLEHEROES</span>
        </div>
        <h1>Brave stories for <span class="shiny">little patients</span></h1>
        <p class="hero-tagline">
            Personalised, age-appropriate storybooks that help kids feel like the hero
            of their own care journey — written by AI, grounded in pediatric guidance.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ───────────────── status pill ─────────────────
if backend_up:
    oai = backend_health and backend_health.get("openai_configured")
    kb = backend_health and backend_health.get("knowledge_base_loaded")
    if oai and kb:
        status_class, status_text = "ok", "All systems ready"
    elif kb:
        status_class, status_text = "warn", "Text-only mode (no OpenAI key)"
    else:
        status_class, status_text = "warn", "Limited (no knowledge base)"
else:
    status_class, status_text = "err", "Backend offline"

st.markdown(
    f"""
    <div class="status-row">
        <div class="status-pill {status_class}">
            <span class="dot"></span>{status_text}
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ───────────────── form (in main page) ─────────────────
def _step_header(num: int, title: str, sub: str) -> None:
    st.markdown(
        f"""
        <div class="step-header">
            <span class="step-badge">{num}</span>
            <div>
                <div class="step-title">{title}</div>
                <div class="step-sub">{sub}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


_step_header(1, "Tell us about them", "Their name and age — the story is built around the answer.")
n_col, a_col = st.columns([3, 2])
with n_col:
    st.text_input(
        "Child's name",
        key="child_name",
        placeholder="e.g. Emma",
        max_chars=40,
    )
with a_col:
    st.slider("Age", min_value=3, max_value=18, key="child_age")

_step_header(2, "Their medical journey", "Pick a quick option — or type your own below.")
chip_cols = st.columns(6, gap="small")
for i, (label, value) in enumerate(CONDITION_CHIPS):
    with chip_cols[i]:
        st.button(
            label,
            key=f"chip_cond_{value}",
            on_click=_set_chip,
            args=("condition_input", value),
            type=("primary" if st.session_state.condition_input == value else "secondary"),
            use_container_width=True,
        )
st.text_input(
    "Medical condition",
    key="condition_input",
    placeholder="Type a condition…",
    max_chars=120,
    label_visibility="collapsed",
)

_step_header(3, "What they love", "We'll weave their interests right into the story.")
int_cols = st.columns(6, gap="small")
for i, (label, value) in enumerate(INTEREST_CHIPS):
    with int_cols[i]:
        st.button(
            label,
            key=f"chip_int_{i}",
            on_click=_set_chip,
            args=("interests_input", value),
            type=("primary" if st.session_state.interests_input == value else "secondary"),
            use_container_width=True,
        )
st.text_input(
    "Interests",
    key="interests_input",
    placeholder="Type interests (comma-separated)…",
    max_chars=200,
    label_visibility="collapsed",
)

_step_header(4, "Pick a format", "Text-only is instant. Illustrated takes ~30–45 seconds.")
st.radio(
    "Story format",
    options=["Text story", "Illustrated storybook (PDF)"],
    key="output_type",
    label_visibility="collapsed",
    horizontal=True,
)

# ───────────────── submit ─────────────────
can_submit = (
    backend_up
    and st.session_state.child_name.strip()
    and st.session_state.condition_input.strip()
    and st.session_state.interests_input.strip()
)

st.markdown('<div class="submit-wrap">', unsafe_allow_html=True)
sub_l, sub_m, sub_r = st.columns([1, 2, 1])
with sub_m:
    generate_clicked = st.button(
        "✨  Create my story",
        type="primary",
        use_container_width=True,
        disabled=not can_submit,
        key="submit_btn",
    )
    if not backend_up:
        st.caption("Start the backend to enable generation.")
    elif not can_submit:
        st.caption("Fill in name, condition, and interests to continue.")
st.markdown("</div>", unsafe_allow_html=True)


# ───────────────── handler ─────────────────
def _generate(child_name: str, age: int, condition: str, interests: str, mode: str) -> None:
    output_format = "storybook" if "storybook" in mode.lower() else "text"
    progress = st.progress(0, text="Drafting your story…")
    try:
        progress.progress(25, text="Drafting your story…")
        r = requests.post(
            f"{BACKEND_URL}/generate-story",
            json={
                "child_name": child_name,
                "age": age,
                "condition": condition,
                "interests": interests,
                "output_type": output_format,
            },
            timeout=600,
        )
        progress.progress(100, text="Done")
        progress.empty()
    except requests.exceptions.Timeout:
        progress.empty()
        st.error("Generation timed out. Try the text-only format for a faster result.")
        return
    except requests.exceptions.RequestException as e:
        progress.empty()
        st.error(f"Couldn't reach the backend: {e}")
        return

    if not r.ok:
        st.error(f"Generation failed (HTTP {r.status_code}). {r.text[:300]}")
        return

    st.session_state.last_result = r.json()
    st.session_state.last_request = {
        "child_name": child_name,
        "condition": condition,
        "mode": output_format,
    }


if generate_clicked and can_submit:
    _generate(
        st.session_state.child_name.strip(),
        int(st.session_state.child_age),
        st.session_state.condition_input.strip(),
        st.session_state.interests_input.strip(),
        st.session_state.output_type,
    )

# ───────────────── result panel ─────────────────
result = st.session_state.last_result
last_req = st.session_state.last_request

if result and last_req:
    name = last_req["child_name"]
    has_pdf = bool(result.get("pdf_data"))
    has_pages = bool(result.get("pages"))

    if has_pdf:
        st.balloons()

    st.markdown(
        f"""
        <div class="result-row">
            <div class="result-banner">
                <span class="check">✓</span>{name}'s story is ready
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    story_html = result["story"].replace("\n", "<br><br>")
    st.markdown(
        f"""
        <article class="story-card">
            <header>
                <span class="story-eyebrow">A brave adventure for</span>
                <h2>{name}</h2>
            </header>
            <div class="story-body">{story_html}</div>
        </article>
        """,
        unsafe_allow_html=True,
    )

    if has_pages:
        st.markdown('<div class="section-label">Illustrated preview</div>', unsafe_allow_html=True)
        for i, page in enumerate(result["pages"]):
            cols = st.columns([1, 1], gap="medium")
            img_left = i % 2 == 0
            with cols[0 if img_left else 1]:
                st.image(base64.b64decode(page["image"]), use_container_width=True)
            with cols[1 if img_left else 0]:
                st.markdown(
                    f"""
                    <div class="page-caption">
                        <span class="page-num">Page {page['page']}</span>
                        <p>{page['text']}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    dl_cols = st.columns(2 if has_pdf else 1)
    with dl_cols[0]:
        st.download_button(
            "Download story (.txt)",
            data=result["story"],
            file_name=f"{name}_story.txt",
            mime="text/plain",
            use_container_width=True,
        )
    if has_pdf:
        with dl_cols[1]:
            st.download_button(
                "Download storybook (.pdf)",
                data=base64.b64decode(result["pdf_data"]),
                file_name=f"{name}_storybook.pdf",
                mime="application/pdf",
                use_container_width=True,
                type="primary",
            )

    if result.get("message"):
        st.info(result["message"])

# ───────────────── how it works strip ─────────────────
st.markdown('<div class="section-label main">How it works</div>', unsafe_allow_html=True)
steps = [
    ("📝", "Tell us about them", "Name, age, condition, and what they love."),
    ("✨", "We write the story", "Grounded in pediatric guidance, age-appropriate."),
    ("🎨", "Optional illustrations", "Four custom AI illustrations bound into a PDF."),
    ("📖", "Read together", "Print, share, or save it as a memory."),
]
hw_cols = st.columns(4, gap="small")
for col, (icon, title, body) in zip(hw_cols, steps):
    with col:
        st.markdown(
            f"""
            <div class="step-card">
                <div class="step-icon">{icon}</div>
                <div class="step-card-title">{title}</div>
                <div class="step-card-body">{body}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

st.markdown(
    '<footer class="footer">Made with care for little heroes 💙</footer>',
    unsafe_allow_html=True,
)
