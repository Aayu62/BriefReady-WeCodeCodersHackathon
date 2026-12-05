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

## Upcoming Phases
- **Phase 3:** Gemini Structured Extraction (`google-genai`), Entailment Check, Prioritized Question Builder, Confirmed-Only Brief Builder & Evaluation Script.
- **Phase 4:** Streamlit Editorial Workbench UI following `Frontend_Inspiration` (`#F9FAF6` warm paper, `#012D1D` forest green, `#AC3400` terracotta, Fraunces/Recursive/Chivo Mono typography, 3-pane layout).
- **Phase 5:** End-to-end verification, Section 09 benchmark report, and Streamlit Cloud deployment documentation.
