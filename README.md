<div align="center">

<img src="https://cdn-icons-png.flaticon.com/512/2232/2232688.png" width="96" alt="LittleHeroes logo">

# LittleHeroes

**Personalised storybooks that turn medical procedures into brave adventures.**

Children often struggle to understand medical conditions, and that gap quickly becomes fear.
LittleHeroes uses AI to write age-appropriate stories where the child *is* the hero —
braces become magical train tracks, fillings become tooth-castle repairs, eye exams become
quests for hidden treasure.

Built in 24 hours for the **Cursor Hackathon 2025**. Designed for parents and pediatric clinicians.

[Quickstart](#quickstart) ·
[Architecture](#architecture) ·
[Configuration](#configuration) ·
[API](#api-reference) ·
[Roadmap](#roadmap)

</div>

---

## Why this exists

Medical procedures are some of the most stressful moments in a child's life — and the
gap between *what's about to happen* and *what the child understands* is where most of
the anxiety lives. Stories close that gap better than explanations: they make abstract
concepts concrete, they give the child a role, and they reframe the unfamiliar as an
adventure.

LittleHeroes generates a personalised, illustrated storybook in minutes. A parent or
clinician supplies the child's name, age, condition, and interests; the system retrieves
relevant pediatric medical context, writes a story grounded in it, and (optionally)
illustrates a 4-page printable PDF.

## Features

- **Personalised narrative** — every story is written around the child's name, age,
  condition, and interests. The treatment is reframed as a positive journey.
- **RAG-grounded** — story generation is anchored to a curated pediatric knowledge base
  (dental, vision, age guidelines) so descriptions stay clinically reasonable.
- **4-page illustrated PDF** — optional storybook output with custom AI illustrations,
  cover page, and print-ready typography.
- **Parallel illustration pipeline** — the four DALL·E 3 calls run concurrently
  (~30–45 s end-to-end vs. 2–3 min sequential).
- **Persistent vector index** — FAISS index is built once and cached on disk between
  restarts.
- **Safety guardrail** — generated text and image prompts are screened against an
  unsafe-term list before any image is requested.
- **Glassy modern UI** — animated gradient background, frosted-glass cards, no sidebar,
  step-by-step form on the home page.

## Quickstart

```bash
# 1. Clone and enter the project
git clone <your-repo-url> littleheroes && cd littleheroes

# 2. Install dependencies (Python 3.10+ recommended)
python -m venv venv
source venv/Scripts/activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

# 3. Configure your API keys
cp .env.example .env
#  → fill in ANTHROPIC_API_KEY (required) and OPENAI_API_KEY (optional, for illustrations)

# 4. Boot both services
./run.sh
```

Open <http://localhost:8501> and you're set.

The first run downloads the `sentence-transformers/all-MiniLM-L6-v2` embedding model
(~90 MB) and builds the FAISS index. Subsequent boots are near-instant.

### Running parts independently

```bash
./run.sh backend     # FastAPI only on :8000
./run.sh frontend    # Streamlit only on :8501 (assumes backend already running)
```

## Architecture

Two processes communicate over HTTP. The backend owns RAG, generation, and PDF
assembly; the frontend is purely presentation.

```
┌────────────────────┐         POST /generate-story         ┌──────────────────────┐
│                    │ ───────────────────────────────────► │                      │
│   Streamlit UI     │                                       │   FastAPI backend    │
│   (frontend/app.py)│ ◄─────────────────────────────────── │   (backend/main.py)  │
│                    │   { story, pdf_data, pages[] }       │                      │
└────────────────────┘                                       └──────────┬───────────┘
                                                                        │
                       ┌────────────────┬──────────────────┬────────────┴───────────┐
                       ▼                ▼                  ▼                        ▼
                 FAISS vector     Anthropic API      OpenAI DALL·E 3        ReportLab PDF
                 store (kb/*.md)  (Haiku 4.5)        (4 illustrations,      assembly
                                  story generation   parallel)
```

### Story-generation pipeline

1. **Retrieval.** `retrieve_medical_context()` runs a `k=3` similarity search over the
   markdown knowledge base using local sentence-transformer embeddings (FAISS, persisted
   to `.faiss_index/`).
2. **Story.** The Anthropic API (default `claude-haiku-4-5-20251001`, override via
   `ANTHROPIC_MODEL`) writes a 5–7 paragraph narrative grounded in the retrieved
   context.
3. **Safety check.** Story text plus per-page text and illustration prompts are
   regex-matched against an unsafe-term list (`scary`, `painful`, `kill`, …) using
   word boundaries. Any hit short-circuits with a 400.
4. **Storybook branch** *(when `output_type == "storybook"`)*. The model splits the
   story into 4 pages with illustration prompts. The four DALL·E 3 calls run **in
   parallel** via `asyncio.gather` + `asyncio.to_thread`. ReportLab assembles the
   cover and illustrated pages into a PDF, returned base64-encoded alongside per-page
   PNGs.

### Project layout

```
.
├── backend/
│   └── main.py              # FastAPI app, RAG, generation, PDF
├── frontend/
│   ├── app.py               # Streamlit UI (no sidebar, step-by-step form)
│   └── static/style.css     # Animated gradient + glass-morphism design system
├── knowledge_base/
│   ├── dental/              # braces, cavities, tooth_extraction
│   ├── vision/              # eye_exam, glasses, myopia
│   └── age_guidelines/      # ages_3-5, ages_6-8, ages_9-12
├── scripts/
│   └── generate_kb.py       # Optional regenerator for the markdown corpus
├── .faiss_index/            # Persisted FAISS index (auto-created, gitignored)
├── run.sh                   # Bootstraps backend + frontend
├── requirements.txt
└── .env.example
```

## Configuration

All configuration is environment-driven. See `.env.example` for the full list.

| Variable             | Required | Default                                                    | Purpose                                     |
| -------------------- | -------- | ---------------------------------------------------------- | ------------------------------------------- |
| `ANTHROPIC_API_KEY`  | yes      | —                                                          | Story generation                            |
| `OPENAI_API_KEY`     | no       | —                                                          | DALL·E 3 illustrations (PDF still works without; just no images) |
| `ANTHROPIC_MODEL`    | no       | `claude-haiku-4-5-20251001`                                | Override the Anthropic model ID             |
| `BACKEND_URL`        | no       | `http://localhost:8000`                                    | Frontend → backend URL                      |
| `ALLOWED_ORIGINS`    | no       | `http://localhost:8501,http://127.0.0.1:8501`              | CORS allow-list (comma-separated)           |
| `BACKEND_PORT`       | no       | `8000`                                                     | Read by `run.sh`                            |
| `FRONTEND_PORT`      | no       | `8501`                                                     | Read by `run.sh`                            |
| `PYTHONIOENCODING`   | no       | `utf-8` (set by `run.sh`)                                  | Required on Windows — backend prints emoji  |

## API Reference

### `POST /generate-story`

```json
{
  "child_name": "Emma",
  "age": 7,
  "condition": "braces",
  "interests": "dinosaurs, space",
  "output_type": "storybook"
}
```

| Field         | Type                              | Notes                                                          |
| ------------- | --------------------------------- | -------------------------------------------------------------- |
| `child_name`  | string                            | First name only — used in the story                            |
| `age`         | integer                           | 3–18                                                           |
| `condition`   | string                            | Free text; `braces`, `cavities`, `eye exam`, etc. work well    |
| `interests`   | string                            | Comma-separated; woven into the narrative                      |
| `output_type` | `"text"` \| `"storybook"`         | `storybook` triggers illustration + PDF (~30–45 s)             |

**Response**

```json
{
  "story":     "Emma loved dinosaurs more than anything...",
  "success":   true,
  "condition": "braces",
  "pdf_data":  "JVBERi0xLjQK...",        // base64-encoded PDF (storybook mode only)
  "pages": [
    { "page": 1, "text": "...", "image": "<base64-png>" },
    ...
  ],
  "message": null
}
```

### `GET /health`

```json
{
  "status": "healthy",
  "knowledge_base_loaded": true,
  "openai_configured": true
}
```

## Knowledge base

The corpus lives in `knowledge_base/**/*.md`. Subdirectories (`dental/`, `vision/`,
`age_guidelines/`) are organisational — the loader flattens them into a single FAISS
index. To extend the system to a new condition, drop a markdown file into the relevant
folder and delete `.faiss_index/` to force a rebuild.

The included topics:

| Domain         | Conditions                                  |
| -------------- | ------------------------------------------- |
| Dental         | Braces, cavities, tooth extraction          |
| Vision         | Eye exam, glasses, myopia                   |
| Age guidelines | Ages 3–5, 6–8, 9–12                         |

## Tech stack

- **Backend** — FastAPI · LangChain (community + huggingface + text-splitters) ·
  FAISS · sentence-transformers · Anthropic SDK · OpenAI SDK · ReportLab
- **Frontend** — Streamlit + custom CSS (animated gradient, frosted glass,
  reactbits-inspired effects)
- **Models** — Anthropic Haiku 4.5 (story), OpenAI DALL·E 3 (illustrations),
  `all-MiniLM-L6-v2` (embeddings)

## Safety

- Generated text *and* image prompts are passed through `safety_check()`, which uses
  word-boundary regex against an unsafe-term list (`scary`, `painful`, `kill`, …)
  before any DALL·E call goes out.
- The system prompt explicitly bans scary or painful descriptions and asks for an
  empowering tone.
- This is a hackathon-grade backstop — it is **not** a substitute for clinical review
  or a production-grade content-moderation system.

## Roadmap

These are real next steps, not aspirational:

- Replace the regex safety check with a structured LLM moderation pass
- Replace string-parsed page splitting with structured tool-call JSON output
- Optional ElevenLabs narration on each page
- Migrate from DALL·E 3 to `gpt-image-1` for better character consistency across pages
- Multi-language support (Spanish, Bahasa Malaysia)
- Save/share library — let parents revisit a child's previous stories

## Development

There is no test suite, linter, or formatter configured. If you add one, mention it here.

```bash
# Re-build the FAISS index (e.g. after adding new knowledge_base files)
rm -rf .faiss_index/

# Probe the backend without booting Streamlit
curl http://localhost:8000/health
```

## The team

Built for the **Cursor Hackathon 2025** by:

| Role          | Name                              |
| ------------- | --------------------------------- |
| Team Leader   | Muhd Arif Fahmi                   |
| Member        | Chan Boon Hong                    |
| Member        | Akmal Hakimi Bin Abd Rashid       |
| Member        | Khairul Aqib                      |

## Acknowledgements

- Built during a 24-hour hackathon as an exercise in turning empathy into infrastructure.
- UI motion language inspired by [reactbits.dev](https://reactbits.dev/), reimplemented
  in pure CSS for Streamlit compatibility.

## License

MIT — do something kind with it.
