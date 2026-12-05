# BriefReady — Architecture & Technical Decisions

> **Event:** CodeAstra India 2026 (WeCodeCoders) — Round 2 & Round 3 Technical Documentation  
> **Team:** Singularity (Ayush Kumar, Solo Participant)

---

## 1. System Overview

BriefReady converts a single unstructured client request (WhatsApp, chat, or email) into a verifiable, human-editable project brief without inventing assumptions. Its architecture pairs **Gemini structured extraction** (`gemini-3.5-flash-lite`) with **deterministic Python guardrails** so every `Confirmed` or `Unclear` requirement is backed by an exact character span in the original input, and every unresolved field stays explicitly labeled `"To be confirmed"`.

```mermaid
flowchart LR
    S1["1. Immutable Input"] --> S2["2. Offset Indexer"]
    S2 --> S3["3. Gemini Structured Extraction"]
    S3 --> S4["4. Hybrid Span / FAISS Retriever"]
    S4 --> S5["5. Deterministic Quote & Entailment Verifier"]
    S5 --> S6["6. Vague-Term & Domain Gap Audit"]
    S6 --> S7["7. Prioritized Question Builder"]
    S7 --> S8["8. Confirmed-Only Brief & Checklist"]
    S8 --> S9["9. Telemetry & Human Review UI"]
```

---

## 2. Module Map

| Module | Responsibility | Pipeline Stages |
| :--- | :--- | :--- |
| [src/schemas.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/schemas.py) | Strict Pydantic v2 models (`IndexedRequest`, `CandidateRequirement`, `VerifiedRequirement`, `DraftBrief`, `AuditMetrics`, `AuditResult`) | Cross-cutting |
| [src/indexer.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/indexer.py) | Preserves raw text, segments sentences with character offsets, and builds offset-preserving normalized maps | Stages 1–2 |
| [src/extractor.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/extractor.py) | Gemini `response_schema` JSON extractor (`gemini-3.5-flash-lite`), secondary semantic entailment check, and offline heuristic fallback | Stages 3 & 5b |
| [src/retriever.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/retriever.py) | Hybrid passage retriever (`span` mode for short chats; `faiss-cpu` with `gemini-embedding-001` or TF-IDF fallback for longer briefs) | Stage 4 |
| [src/verifier.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/verifier.py) | Deterministic exact/normalized quote verification, vague-only claim downgrades, and `needs_human_review` flags | Stage 5 |
| [src/gap_detector.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/gap_detector.py) | Deterministic vague-term scanner + domain checklists (`web_development`, `ui_ux_design`, `print_editing`, `general`) | Stage 6 |
| [src/brief_builder.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/brief_builder.py) | Priority-ranked deduplicated question builder, Confirmed-Only brief compiler (`To be confirmed` enforcement), and Markdown export | Stages 7–8 |
| [src/pipeline.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/pipeline.py) | End-to-end 9-stage orchestrator emitting stage traces and Section 09 integrity metrics | Stages 1–9 |
| [src/ui_helpers.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/src/ui_helpers.py) & [app.py](file:///c:/Users/KIIT0001/BriefReady-WeCodeCodersHackathon/app.py) | 3-pane Editorial Workbench UI (`#F9FAF6` paper, `#012D1D` forest green, `#AC3400` terracotta), safe inline span highlights, human overrides, editable brief, and clipboard/file exports | Stage 9 UI |

---

## 3. Main Technical Decisions & Rationale

1. **Offset-Preserving Normalization (`src/indexer.py`)**
   - *Challenge:* LLMs frequently normalize smart quotes (`“”` → `""`), dashes (`—` → `-`), or multi-line spacing when quoting text, breaking naive `quote in raw_text` checks.
   - *Decision:* `normalize_with_offsets` produces a normalized string alongside a per-character `norm_to_raw` mapping back to `raw_text` character indices. Any normalized match still resolves to the exact verbatim slice in the immutable original request.

2. **Fail-Closed Verification + Secondary Entailment (`src/verifier.py` & `src/extractor.py`)**
   - *Challenge:* LLMs can invent plausible features (e.g., assuming "admin inventory dashboard" from "e-commerce") or mark subjective adjectives ("modern", "ASAP") as `Confirmed`.
   - *Decision:* Every `Confirmed` candidate must pass deterministic substring/offset verification AND subjective-phrase filtering; otherwise it is automatically downgraded to `Unclear` with `needs_human_review = True`. Optional Gemini semantic entailment (`verify_entailment_with_gemini`) performs a second pass against surviving `Confirmed` claims.

3. **Lightweight Hybrid FAISS Retrieval (`src/retriever.py`)**
   - *Challenge:* Bundling `sentence-transformers` + PyTorch adds ~1.5–2 GB overhead that risks hitting Streamlit Community Cloud's 1 GB RAM limit and slows cold starts.
   - *Decision:* Short messages (`<= 4` segments) use fast deterministic span scoring (`mode="span"`). Longer multi-paragraph briefs index segments in `faiss.IndexFlatIP` using `gemini-embedding-001` (`mode="faiss_gemini"`) with an automatic TF-IDF FAISS fallback (`mode="faiss_tfidf"`) when offline.

4. **Confirmed-Only Brief Isolation (`src/brief_builder.py`)**
   - *Decision:* `build_draft_brief` reads exclusively from items whose final verified state is `Confirmed` with `exact_match` or `normalized_match`. All empty or unresolved sections explicitly emit `"To be confirmed"`.

5. **Safe UI Rendering & Versioned Edit State (`app.py`, `src/ui_helpers.py`)**
   - *Decision:* HTML highlights escape untrusted user characters (`html.escape`) before wrapping non-overlapping `<mark>` spans. Pure-HTML cards and CSS use `st.html(...)` rather than `st.markdown(..., unsafe_allow_html=True)` so Streamlit 1.57 never treats indented styles as Markdown code blocks. `starlette>=0.46.0,<1.0.0` is pinned in `requirements.txt` to avoid Starlette 1.10.0's GZipMiddleware incompatibility with Streamlit 1.57.0 static routes.

---

## 4. The Three Core Improvements Delivered (Committed in Round 1)

1. **Deterministic Evidence-Backed Classification:** Enforces exact/normalized span verification and subjective-phrase guardrails on every `Confirmed` and `Unclear` item.
2. **Context-Aware Missing-Decision Detection:** Pairs LLM extraction with curated checklists for **Web Development**, **UI/UX Design**, and **Print & Editing** (dimensions, GSM/finish, CMYK/bleed artwork, quantities) while respecting decisions already satisfied in the prompt.
3. **Assumption-Resistant Editable Brief Generation:** Compiles briefs strictly from verified `Confirmed` requirements, labels every unresolved field `To be confirmed`, supports live human-in-the-loop overrides, and exports directly via clipboard or `.md`/`.txt` download.

---

## 5. Responsible Design, Privacy & Security

- **Stateless Processing:** Client messages are processed in session memory only; no database or third-party CRM persists user inputs.
- **Secret Handling:** `GEMINI_API_KEY` is loaded server-side via `.env` (git-ignored) or Streamlit Secrets; optional user-provided keys use password-masked session inputs.
- **XSS Mitigation:** All pasted client text and LLM rationales are HTML-escaped before rendering in the browser.
- **Human Oversight:** Flagged items (`needs_human_review`) and human override buttons (`Mark Confirmed` / `Mark Unclear`) keep the freelancer in final editorial control.

---

## 6. Known Limitations & Future Roadmap

- **Current MVP Boundaries (Intentional Scope):** Single-message input, no user authentication, no persistent cloud workspace, and English-first heuristic/checklist rules.
- **Roadmap Beyond Hackathon:**
  1. Domain profiles for video editing and digital marketing.
  2. Shareable read-only client clarification links that auto-populate `To be confirmed` fields upon client reply.
  3. Multi-channel PDF RFP & email-thread ingestion with page/timestamp citations.
  4. Multilingual & code-mixed (e.g., Hinglish) extraction and verification.
  5. Scope-change diff tracking against an approved baseline brief.
