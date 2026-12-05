# BriefReady — Evidence-Based Project Brief Review

> **Analyze first. Clarify second. Build with confidence.**  
> Turning unstructured WhatsApp, chat, and email client requests into verifiable, editable project briefs—without inventing assumptions.

**Event:** CodeAstra India 2026 — National Hackathon by WeCodeCoders  
**Team:** Singularity · **Participant:** Ayush Kumar (Solo Founder, Architect & Full-Stack Developer)

---

## What BriefReady Solves

Freelancers and small service teams frequently receive vague project requests such as:
> *"I need a modern e-commerce website for my clothing brand as soon as possible. It should have all the basic features, user login, and online payments."*

Instead of silently guessing page counts, payment providers, deadlines, or asset ownership, BriefReady audits the pasted message through a **9-stage hybrid retrieval & deterministic verification pipeline** and presents a **3-pane Editorial Workbench**:

1. **Client Request (Immutable):** Preserves exact client wording side-by-side with color-coded inline span highlights (`Confirmed` vs `Unclear`) and character offsets.
2. **Three-Way Requirement Audit & Prioritized Questions:** Categorizes items strictly as **Confirmed**, **Unclear**, or **Missing**; verifies every quote against raw character offsets; flags subjective terms and domain-specific missing decisions (**Web Development**, **UI/UX Design**, **Print & Editing**); and outputs ranked, copy-ready client questions.
3. **Confirmed-Only Editable Brief & Checklist:** Populates brief sections solely from verified `Confirmed` items, explicitly marks all unresolved fields **`To be confirmed`**, supports inline editing + human overrides, and exports to clipboard or `.md` / `.txt`.

---

## Quickstart (Local Setup)

### 1. Clone & Install Dependencies
```powershell
git clone https://github.com/Aayu62/BriefReady-WeCodeCodersHackathon.git
cd BriefReady-WeCodeCodersHackathon
python -m pip install -r requirements.txt
```

### 2. Configure Gemini API Key (Optional — Offline Fallback Supported)
Copy `.env.example` to `.env` and add your Google AI Studio Gemini API key:
```powershell
copy .env.example .env
# Edit .env and set GEMINI_API_KEY=AQ....
```
> **Note:** If no `GEMINI_API_KEY` is configured, BriefReady automatically runs in deterministic offline heuristic mode—useful for local inspection and zero-network testing.

### 3. Launch the Streamlit Editorial Workbench
```powershell
streamlit run app.py
```

---

## Testing & Benchmark Results

### Automated Test Suite (`pytest`)
```powershell
python -m pytest -v tests/
```
All **21 automated tests** across 4 test suites pass:
- `tests/test_phase1_indexing_and_verifier.py` (6 tests): raw segment offsets, smart-quote/whitespace offset recovery, exact/unwrapped quote matching, hallucinated quote rejection & downgrade, vague-only claim downgrade, `Missing` guardrails.
- `tests/test_phase2_retrieval_and_gaps.py` (7 tests): short-message span retrieval, multi-paragraph `faiss-cpu` retrieval, unverified passage enrichment, vague-term offset scanning, domain detection, Web/Print missing-decision checklists.
- `tests/test_phase3_pipeline.py` (5 tests): end-to-end adversarial hallucination blocking, ranked/deduplicated question synthesis, `"To be confirmed"` Markdown export, 5-sample E2E validation, mocked `google-genai` structured output & entailment checks.
- `tests/test_phase4_ui.py` (3 tests): XSS-safe span HTML preservation, editable Markdown & clipboard component generation, and Streamlit `AppTest` workbench E2E run.

### Section 09 Evaluation Metrics (`scripts/evaluate_metrics.py`)
Evaluated across all 5 realistic client request fixtures in `data/sample_requests.py`:

| Evaluation Mode | Citation Validity Rate | Zero-Hallucination Integrity | Command |
| :--- | :---: | :---: | :--- |
| **Live Gemini (`gemini-3.5-flash-lite`)** | **100.0% (34/34)** | **True (5/5 briefs)** | `python scripts/evaluate_metrics.py --strict` |
| **Offline Heuristic Fallback** | **100.0% (31/31)** | **True (5/5 briefs)** | `python scripts/evaluate_metrics.py` |

---

## Deploying to Streamlit Community Cloud

1. Push the repository to GitHub (`main` branch, entrypoint `app.py`).
2. Create a new app on Streamlit Community Cloud pointing to `app.py`.
3. Under **App Settings → Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your_gemini_api_key_here"
   ```
4. `requirements.txt` pins `starlette>=0.46.0,<1.0.0` alongside `streamlit>=1.45.0,<2.0.0` for clean ASGI static asset serving.

---

## APIs, Models, Libraries & External Disclosures

In accordance with CodeAstra India 2026 (WeCodeCoders) Round 2 & Round 3 rules:
- **LLM & Embedding APIs:** Google GenAI Python SDK (`google-genai`) calling `gemini-3.5-flash-lite` (structured JSON extraction & semantic entailment) and `gemini-embedding-001` (FAISS semantic passage embeddings for long briefs).
- **Core Python Libraries:** `streamlit`, `starlette`, `pydantic`, `faiss-cpu`, `scikit-learn`, `numpy`, `python-dotenv`, `pytest`.
- **Design & Typography Assets:** Custom Editorial Workbench UI theme derived from `Frontend_Inspiration/briefready_design_system.md` using Google Fonts (`Fraunces`, `Recursive`, `Chivo Mono`).
- **Build History:** Full phase-by-phase engineering decisions, bugs caught during testing, and verification logs are documented in [docs/BUILD_JOURNAL.md](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/docs/BUILD_JOURNAL.md) and [docs/ARCHITECTURE.md](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/docs/ARCHITECTURE.md).

---

## Participant & Contribution Details

- **Team Name:** Singularity (Individual Entry — Team Size: 1)
- **Participant:** Ayush Kumar (`ayushbarnwal062@gmail.com`)
- **Contribution:** Solely responsible for Round 1 discovery & proposal, 9-stage pipeline architecture, Pydantic schemas, deterministic quote/offset verification engine, hybrid Span+FAISS retrieval, domain gap checklists, Streamlit Editorial Workbench UI, automated test suite, and documentation.
