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

## Upcoming Phases
- **Phase 2:** Hybrid Evidence Retrieval (Span + FAISS) & Context-Aware Vague/Gap Detector (Web, UI/UX Design, Print/Editing checklists).
- **Phase 3:** Gemini Structured Extraction (`google-genai`), Entailment Check, Prioritized Question Builder, Confirmed-Only Brief Builder & Evaluation Script.
- **Phase 4:** Streamlit Editorial Workbench UI following `Frontend_Inspiration` (`#F9FAF6` warm paper, `#012D1D` forest green, `#AC3400` terracotta, Fraunces/Recursive/Chivo Mono typography, 3-pane layout).
- **Phase 5:** End-to-end verification, Section 09 benchmark report, and Streamlit Cloud deployment documentation.
