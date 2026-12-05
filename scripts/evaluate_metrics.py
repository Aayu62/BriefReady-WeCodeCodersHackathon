"""Evaluation script measuring Round 1 Section 09 metrics across all sample requests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from data.sample_requests import SAMPLE_REQUESTS
from src.pipeline import run_audit_pipeline


def main() -> None:
    strict_live = "--strict" in sys.argv
    api_key = os.getenv("GEMINI_API_KEY")
    mode = "LIVE GEMINI" if api_key else "OFFLINE HEURISTIC FALLBACK"
    print(f"=== BriefReady Section 09 Evaluation ({mode}) ===\n")

    total_cited = 0
    total_valid_citations = 0
    all_zero_hallucination = True

    for name, meta in SAMPLE_REQUESTS.items():
        result = run_audit_pipeline(
            raw_text=meta["text"],
            api_key=api_key,
            enable_llm_entailment=bool(api_key),
            allow_heuristic_fallback=not strict_live,
        )
        m = result.metrics
        total_cited += m.total_cited_items
        total_valid_citations += m.verified_citations_count
        all_zero_hallucination = all_zero_hallucination and m.zero_hallucination_passed

        stage3_summary = next(
            (s.summary for s in result.pipeline_trace if s.stage_number == 3), ""
        )
        print(f"[{name}] domain={result.detected_domain}")
        print(f"  Extractor: {stage3_summary}")
        print(
            f"  Confirmed={m.confirmed_count} | Unclear={m.unclear_count} | "
            f"Downgraded={m.downgraded_count} | Vague={m.vague_terms_flagged} | "
            f"MissingDecisions={m.missing_decisions_flagged}"
        )
        print(
            f"  Citation Validity={m.citation_validity_rate:.0%} "
            f"({m.verified_citations_count}/{m.total_cited_items}) | "
            f"Zero-Hallucination={m.zero_hallucination_passed} | "
            f"Questions={len(result.questions)}"
        )

    overall_rate = (total_valid_citations / total_cited) if total_cited else 1.0
    print("\n--- Summary ---")
    print(f"Overall Citation Validity Rate: {overall_rate:.1%} ({total_valid_citations}/{total_cited})")
    print(f"Zero-Hallucination Integrity Across All Briefs: {all_zero_hallucination}")


if __name__ == "__main__":
    main()
