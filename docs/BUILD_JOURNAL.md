# BriefReady — Engineering Build Journal

> **Project:** BriefReady (Evidence-Based Project Brief Review)  
> **Event:** CodeAstra India 2026 — National Hackathon by WeCodeCoders  
> **Team:** Singularity (Ayush Kumar)  
> **Design System:** `Frontend_Inspiration/briefready_design_system.md` (BriefReady Editorial Workbench)

This journal documents each development phase, architectural decision, edge case uncovered, and verification test result across the Round 2 build.

---

## Phase 1: Core Schemas, Text Indexing & Deterministic Quote Verification

**Status:** Completed & Tested  
**Files Added:**
- `src/schemas.py` — Strict Pydantic v2 data contracts (`IndexedRequest`, `CandidateRequirement`, `VerifiedRequirement`, `VagueTermFinding`, `MissingDecisionItem`, `ClarificationQuestion`, `DraftBrief`, `AuditMetrics`, `AuditResult`).
- `src/indexer.py` — Stage 1 & Stage 2 implementation (`index_request`, `normalize_with_offsets`, `segment_sentences`).
- `src/verifier.py` — Stage 5 deterministic verification engine (`verify_quote_in_source`, `is_vague_only_quote`, `verify_requirements`).
- `data/sample_requests.py` — 5 realistic client request fixtures spanning WhatsApp e-commerce, local clinic landing page, UI/UX redesign, commercial print shop, and a multi-paragraph B2B SaaS email brief.
- `tests/test_phase1_indexing_and_verifier.py` — 6 automated unit tests.

### Key Architectural Decisions
1. **Offset-Preserving Normalization (`src/indexer.py`):**  
   Naive `quote in raw_text` checks break when an LLM normalizes smart quotes (`“ ”` → `" "`), em-dashes (`—` → `-`), or multi-line whitespace. Rather than losing raw character positions by normalizing destructively, `normalize_with_offsets()` maintains a per-character `norm_to_raw` index map (`raw_start`, `raw_end`). Whenever a normalized quote matches, BriefReady resolves the exact slice in the immutable `raw_text` so side-by-side UI highlights remain character-accurate.
2. **Fail-Closed Deterministic Guardrails (`src/verifier.py`):**  
   Any `Confirmed` candidate whose quote is missing, fabricated (`unverified`), or consists solely of subjective/vague wording (e.g., `"modern"`, `"basic features"`, `"as soon as possible"`) is automatically downgraded to `Unclear` with `needs_human_review = True` and an explicit `guardrail_notes` entry.
3. **Immutable Audit Trail (`original_classification` vs `classification`):**  
   `VerifiedRequirement` stores both the pre-verification label and the post-guardrail label so Phase 3 metrics can compute exact downgrade rates and Zero-Hallucination Integrity.

### Phase 1 Test Results
Ran `python -m pytest -v tests/test_phase1_indexing_and_verifier.py`:
- **6 passed in 0.17s**
  - `test_index_request_preserves_raw_text_and_segments` — PASSED
  - `test_offset_preserving_normalization_maps_back_to_exact_raw_slice` — PASSED
  - `test_verify_quote_exact_and_unwrapped` — PASSED
  - `test_hallucinated_quote_is_rejected_and_downgraded` — PASSED
  - `test_vague_only_quotes_cannot_pass_as_confirmed` — PASSED
  - `test_missing_item_guardrail` — PASSED

---

## Phase 2: Hybrid Evidence Retrieval (Span + FAISS) & Context-Aware Gap Detection

**Status:** Completed & Tested  
**Files Added:**
- `src/retriever.py` — Stage 4 hybrid passage retriever (`HybridEvidenceRetriever`, `RetrievedPassage`, `enrich_requirements_with_retrieval`).
- `src/gap_detector.py` — Stage 6 deterministic vague-term scanner (`detect_vague_terms`), domain classifier (`detect_project_domain`), and context-aware missing-decision checklists (`detect_missing_decisions`).
- `tests/test_phase2_retrieval_and_gaps.py` — 7 automated unit tests covering span retrieval, FAISS retrieval, unverified quote passage enrichment, vague-term offset scanning, domain detection, and domain checklists.

### Key Architectural Decisions
1. **3-Mode Hybrid Retrieval (`src/retriever.py`):**
   - **Short requests (`<= 4` segments):** Direct deterministic token/substring span scoring (`mode="span"`) with zero external model latency.
   - **Multi-paragraph briefs (`> 4` segments):** Indexes segments with `faiss.IndexFlatIP` using Gemini embeddings (`gemini-embedding-001`, `mode="faiss_gemini"`) when `GEMINI_API_KEY` is present, and automatically falls back to L2-normalized TF-IDF vectors inside FAISS (`mode="faiss_tfidf"`) when running offline or in unit tests.
2. **Context-Aware Checklists (`src/gap_detector.py`):**
   - Evaluates domain-specific checklists (`web_development`, `ui_ux_design`, `print_editing`, and `general`) against both raw text cues and already-confirmed `VerifiedRequirement` items, ensuring stated parameters (such as concrete calendar dates or explicit asset ownership) are not falsely flagged as missing.
   - Print checklist incorporates the exact parameters identified in Round 1 discovery (finished dimensions, paper GSM/finish, print-ready CMYK/bleed artwork, and quantities).

### Bugs Caught & Fixed During Phase 2 Testing
1. **Vague-phrase boundary precision:** Refined `"basic features"` regex so it highlights `"basic features"` cleanly without absorbing surrounding determiners (`"all the"`).
2. **Multi-word role & print descriptors:** Expanded `_has_asset_ownership` (`our marketing lead will supply...`) and `_has_print_quantity` (`500 event brochures`, `4 roll-up standees`) to tolerate multi-word noun modifiers.
3. **Preposition-optional day deadlines:** Updated `_has_concrete_date` to match standalone `"this Friday"` in addition to `"by Friday"`.

### Phase 2 Test Results
Ran `python -m pytest -v tests/`:
- **13 passed in 1.97s** (all 6 Phase 1 tests + all 7 Phase 2 tests).

---

## Phase 3: Gemini Structured Extraction, Question Drafting, Brief Builder & 9-Stage Pipeline

**Status:** Completed & Tested  
**Files Added:**
- `src/extractor.py` — Stage 3 Gemini structured JSON extractor (`extract_with_gemini` via `google-genai` `response_schema=ExtractionBatch`), Stage 5b secondary semantic entailment check (`verify_entailment_with_gemini`), and deterministic offline fallback (`extract_heuristic_fallback`).
- `src/brief_builder.py` — Stages 7 & 8: prioritized, topic-deduplicated client question builder (`build_clarification_questions`, `format_questions_for_copy`) and assumption-resistant brief & checklist compiler (`build_draft_brief`, `render_brief_markdown`) that enforces `"To be confirmed"` on all unresolved fields.
- `src/pipeline.py` — Complete 9-stage orchestrator (`run_audit_pipeline`, `compute_audit_metrics`) emitting stage-by-stage `pipeline_trace` logs and Section 09 telemetry (`Citation Validity Rate`, `Zero-Hallucination Integrity`).
- `scripts/evaluate_metrics.py` — Evaluation runner computing Section 09 metrics across all 5 sample briefs.
- `tests/test_phase3_pipeline.py` — 5 end-to-end tests covering adversarial hallucination injection, question ranking/deduplication, Markdown export, all 5 samples, and mocked `google.genai.Client` structured extraction + entailment downgrades.

### Key Architectural Decisions
1. **Strict Schema + Zero Temperature (`src/extractor.py`):**  
   Gemini extraction uses `temperature=0.0` and `response_schema=ExtractionBatch` with explicit system instructions forbidding assumption-making and requiring exact substring quotes for `Confirmed` and `Unclear` items.
2. **Two-Layer Defense Against Subtle Wishes (`verify_entailment_with_gemini`):**  
   Beyond deterministic substring/offset matching (Stage 5), items surviving as `Confirmed` undergo a semantic entailment check to catch phrases that are technically verbatim in the input yet too underspecified to lock scope (e.g., `"online payments"` without specifying provider/flow).
3. **Confirmed-Only Brief Isolation (`src/brief_builder.py`):**  
   `build_draft_brief` filters strictly for items with `classification == "Confirmed"` AND `verification_status in ("exact_match", "normalized_match")`. Any empty section automatically renders `"To be confirmed"`.

### Phase 3 Test & Evaluation Results
- Ran `python -m pytest -v tests/`: **18 passed** (6 Phase 1 + 7 Phase 2 + 5 Phase 3 tests).
- **Live Gemini API Verification & Model Migration Fix:**  
  Running `python scripts/evaluate_metrics.py --strict` caught two critical issues early:
  1. `models/gemini-2.5-flash` returned `404 NOT_FOUND` for new AI Studio `AQ.` keys, recommending `models/gemini-3.5-flash-lite`.
  2. Silent fallback masking was eliminated by surfacing exact Stage 3 extractor logs and error details in `src/pipeline.py` and adding `--strict` mode + `.env` loading via `python-dotenv` in `scripts/evaluate_metrics.py`.
- Re-ran `python scripts/evaluate_metrics.py --strict` against **live `gemini-3.5-flash-lite`**:
  - **Overall Citation Validity Rate:** `100.0% (35/35)` across all 5 sample briefs
  - **Zero-Hallucination Integrity Across All Briefs:** `True`
  - On the multi-paragraph B2B SaaS brief, live Gemini extracted 13 candidates (`9 Confirmed`, `3 Unclear`, `12/12` valid citations) and surfaced 6 ranked questions.

---

## Phase 4: Streamlit Editorial Workbench UI (`Frontend_Inspiration` Theme)

**Status:** Completed & Tested  
**Files Added:**
- `.streamlit/config.toml` — Streamlit light editorial palette (`#F9FAF6` paper background, `#F3F4F1` sidebar/secondary surface, `#012D1D` forest green primary, `#1A1C1A` ink).
- `src/ui_helpers.py` — XSS-safe inline span highlighter (`render_annotated_source_html`), editable Markdown compiler (`build_editable_markdown`), and JS clipboard buttons (`copy_button_html`).
- `app.py` — Full 3-pane Streamlit Editorial Workbench (`Fraunces`, `Recursive`, `Chivo Mono` typography; status pill tokens for `Confirmed` / `Unclear` / `Missing`; human-in-the-loop overrides; interactive checklist; one-click copy & `.md`/`.txt` exports; 9-stage pipeline trace tab).
- `tests/test_phase4_ui.py` — 3 automated UI tests including `streamlit.testing.v1.AppTest` end-to-end workbench verification.

### Key Architectural Decisions
1. **Faithful Editorial Workbench Theme (`Frontend_Inspiration`):**  
   Applied the exact color tokens and 3-font hierarchy from `briefready_design_system.md` (`#F9FAF6` archival paper, `#012D1D` forest green, `#AC3400` terracotta alerts, `#E6F2EC`/`#FEF3C7`/`#FFDAD6` status pills, `Fraunces` + `Recursive` + `Chivo Mono`).
2. **Non-Overlapping Safe Source Highlighting (`src/ui_helpers.py`):**  
   `render_annotated_source_html` escapes raw HTML characters before inserting `<mark>` tags and resolves overlapping requirement/vague spans deterministically so 100% of the client's original text is preserved verbatim.
3. **Version-Keyed Editable Brief State (`app.py`):**  
   Using an incrementing `audit_version` state key guarantees that clicking `"Audit Client Request"` or toggling a human-review override (`Mark Confirmed` / `Mark Unclear`) cleanly refreshes all editable brief textareas and checklist boxes without stale widget state.

### Phase 4 Test Results & Live Browser Fixes
- Ran `python -m pytest -v tests/`: **21 passed** (6 Phase 1 + 7 Phase 2 + 5 Phase 3 + 3 Phase 4 tests, including `test_streamlit_app_end_to_end_workbench`).
- **Live Browser & Environment Fixes Caught During `streamlit run app.py`:**
  1. **Starlette 1.10.0 / Streamlit 1.57.0 ASGI Crash:** Diagnosed `RuntimeError: Expected ASGI message 'http.response.start', but got 'http.response.body'` in `starlette_gzip_middleware.py` caused by `starlette 1.10.0`'s refactored `IdentityResponder`. Resolved by constraining `starlette>=0.46.0,<1.0.0`.
  2. **Deprecation & Markdown CSS Leak Fix:** Replaced `st.components.v1.html` with `st.html(..., unsafe_allow_javascript=True)` and moved all CSS (`@import` Google Fonts + Editorial Workbench styles) and HTML cards from `st.markdown(..., unsafe_allow_html=True)` into `st.html(...)` so indented CSS rules never leak into visible Markdown text.
  3. **Test Isolation Fix:** Added `monkeypatch.delenv("GEMINI_API_KEY", raising=False)` to offline Phase 2/3 tests so local unit runs stay deterministic and fast regardless of shell environment variables.

---

## Phase 5: Deployment Readiness, Architecture Docs & Final Verification

**Status:** Completed & Verified  
**Files Added:**
- `requirements.txt` — Pinned dependencies (`streamlit`, `starlette>=0.46.0,<1.0.0`, `google-genai`, `pydantic`, `faiss-cpu`, `scikit-learn`, `numpy`, `python-dotenv`, `pytest`) without heavy PyTorch bloat.
- `.env.example` — Template for local Gemini API key configuration.
- `docs/ARCHITECTURE.md` — Complete Round 2/3 system architecture, Mermaid pipeline diagram, technical decisions, responsible-design controls, and roadmap.
- `README.md` — Project overview, quickstart, Streamlit Cloud deployment guide, verified benchmark tables, API/library disclosures, and solo participant attribution.
