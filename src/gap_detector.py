"""Stage 6: Rule-based vague-term scanner and context-aware project-type gap detector."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from src.schemas import (
    IndexedRequest,
    MissingDecisionItem,
    PriorityLevel,
    ProjectDomain,
    VagueTermFinding,
    VerifiedRequirement,
)


@dataclass(frozen=True)
class VagueRule:
    term: str
    pattern: re.Pattern[str]
    reason: str
    suggested_question: str


VAGUE_RULES: tuple[VagueRule, ...] = (
    VagueRule(
        term="modern",
        pattern=re.compile(r"\bmodern\b", re.IGNORECASE),
        reason="Subjective style adjective without reference sites, color palette, or layout direction.",
        suggested_question="Could you share 2–3 reference websites or visual styles that reflect what 'modern' means for your brand?",
    ),
    VagueRule(
        term="simple",
        pattern=re.compile(r"\bsimple\b", re.IGNORECASE),
        reason="Ambiguous complexity target; 'simple' can mean 1 page or 5 minimal pages.",
        suggested_question="When you say 'simple', how many pages or core sections do you expect at launch?",
    ),
    VagueRule(
        term="clean",
        pattern=re.compile(r"\bclean\b", re.IGNORECASE),
        reason="Subjective visual direction without concrete layout or typography criteria.",
        suggested_question="Are there specific minimalist layouts or brand guidelines you want us to follow for a 'clean' look?",
    ),
    VagueRule(
        term="professional",
        pattern=re.compile(r"\bprofessional\b", re.IGNORECASE),
        reason="Unclear quality/tone benchmark without industry examples or brand assets.",
        suggested_question="Do you have existing brand assets (logo, fonts, tone guidelines) or benchmark sites you consider 'professional'?",
    ),
    VagueRule(
        term="fresh / intuitive",
        pattern=re.compile(r"\b(?:fresh|intuitive|attractive|nice[-\s]?looking|good[-\s]?looking|user[-\s]?friendly)\b", re.IGNORECASE),
        reason="Subjective usability or aesthetic term lacking measurable acceptance criteria.",
        suggested_question="What specific UX improvements or visual benchmarks should we use to evaluate the design?",
    ),
    VagueRule(
        term="basic / standard features",
        pattern=re.compile(r"\b(?:basic|standard|essential)\s+features\b", re.IGNORECASE),
        reason="Open-ended feature bucket that frequently causes scope disagreements later.",
        suggested_question="Which exact features must be included in 'basic features' (e.g., search, filters, wishlist, order tracking, admin edits)?",
    ),
    VagueRule(
        term="ASAP / quickly",
        pattern=re.compile(r"\b(?:as\s+soon\s+as\s+possible|asap|quickly|soon|urgent(?:ly)?)\b", re.IGNORECASE),
        reason="Relative urgency phrase with no calendar target date or milestone deadline.",
        suggested_question="What exact calendar date do you need the final project live or handed over?",
    ),
    VagueRule(
        term="budget-friendly / affordable",
        pattern=re.compile(r"\b(?:budget[-\s]?friendly|affordable|cheap|reasonable\s+price)\b", re.IGNORECASE),
        reason="Unbounded budget expectation without a target range or ceiling.",
        suggested_question="What approximate budget range have you allocated for this project?",
    ),
    VagueRule(
        term="good quality",
        pattern=re.compile(r"\bgood\s+quality\b", re.IGNORECASE),
        reason="Unspecified material/output grade (e.g., paper GSM, resolution, or finish).",
        suggested_question="What exact material grade or technical specification do you expect (e.g., paper GSM, matte/gloss finish)?",
    ),
    VagueRule(
        term="etc.",
        pattern=re.compile(r"\betc\.?(?=\s|$|[,.])", re.IGNORECASE),
        reason="Open-ended list indicator leaving remaining deliverables undefined.",
        suggested_question="Could you list the remaining items covered under 'etc.' so nothing is missed from scope?",
    ),
)


def detect_vague_terms(indexed: IndexedRequest) -> list[VagueTermFinding]:
    """Scan `indexed.raw_text` for subjective/ambiguous wording with exact character offsets."""
    findings: list[VagueTermFinding] = []
    occupied_spans: list[tuple[int, int]] = []

    for rule in VAGUE_RULES:
        for match in rule.pattern.finditer(indexed.raw_text):
            start, end = match.start(), match.end()
            # Avoid duplicate overlapping hits
            if any(start < occ_end and end > occ_start for occ_start, occ_end in occupied_spans):
                continue
            occupied_spans.append((start, end))
            findings.append(
                VagueTermFinding(
                    term=rule.term,
                    matched_text=indexed.raw_text[start:end],
                    span_start=start,
                    span_end=end,
                    reason=rule.reason,
                    suggested_question=rule.suggested_question,
                )
            )

    findings.sort(key=lambda f: f.span_start)
    return findings


_DOMAIN_KEYWORDS: dict[ProjectDomain, tuple[str, ...]] = {
    "web_development": (
        "website",
        "web app",
        "e-commerce",
        "ecommerce",
        "landing page",
        "wordpress",
        "shopify",
        "seo",
        "domain",
        "hosting",
        "online payments",
        "payment gateway",
        "user login",
        "hubspot",
        "cms",
        "blog",
        "google maps",
    ),
    "ui_ux_design": (
        "figma",
        "ui",
        "ux",
        "ui/ux",
        "redesign",
        "wireframe",
        "prototype",
        "mockup",
        "screens",
        "user flow",
        "design system",
        "app ui",
    ),
    "print_editing": (
        "print",
        "brochure",
        "standee",
        "standees",
        "banner",
        "flyer",
        "poster",
        "glossy",
        "matte",
        "gsm",
        "paper",
        "bleed",
        "cmyk",
        "editing",
        "copies",
    ),
}


def detect_project_domain(
    raw_text: str,
    domain_hint: Optional[ProjectDomain] = None,
) -> ProjectDomain:
    """Infer the project domain using keyword scoring, honoring explicit non-general hints."""
    if domain_hint and domain_hint != "general":
        return domain_hint

    lowered = raw_text.lower()
    scores: dict[ProjectDomain, int] = {
        "web_development": 0,
        "ui_ux_design": 0,
        "print_editing": 0,
    }
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                scores[domain] += 1

    best_domain = max(scores, key=lambda d: scores[d])
    if scores[best_domain] == 0:
        return "general"
    return best_domain


@dataclass(frozen=True)
class ChecklistRule:
    key: str
    title: str
    priority: PriorityLevel
    reason: str
    suggested_question: str
    is_satisfied: Callable[[str, list[VerifiedRequirement]], bool]


def _has_confirmed_category_or_keyword(
    verified_reqs: list[VerifiedRequirement],
    categories: tuple[str, ...],
    keywords: tuple[str, ...],
) -> bool:
    for req in verified_reqs:
        if req.classification != "Confirmed":
            continue
        blob = f"{req.title} {req.matched_text or ''} {req.rationale}".lower()
        if req.category in categories and any(kw in blob for kw in keywords):
            return True
    return False


def _has_concrete_date(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    # Matches explicit calendar dates, numeric deadlines, or named day/month targets with a number/day
    date_patterns = (
        r"\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(?:\s+\d{4})?\b",
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b",
        r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b",
        r"\bwithin\s+\d+\s+(?:days?|weeks?|months?)\b",
        r"\bin\s+\d+\s+(?:days?|weeks?|months?)\b",
        r"\b(?:by\s+|for\s+|before\s+|on\s+)?(?:this|next)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        r"\bby\s+end\s+of\s+(?:this|next)\s+(?:week|month)\b",
    )
    lowered = raw_text.lower()
    if any(re.search(pat, lowered) for pat in date_patterns):
        return True
    for req in verified_reqs:
        if req.classification == "Confirmed" and req.category == "timeline" and req.matched_text:
            if re.search(r"\d", req.matched_text):
                return True
    return False


def _has_asset_ownership(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    patterns = (
        r"\b(?:we|client|i|our(?:\s+\w+){1,3})\s+will\s+(?:provide|supply|send|share|give)\b",
        r"\b(?:will|to)\s+(?:provide|supply|send|share)\s+(?:all\s+)?(?:the\s+)?(?:written\s+)?(?:copy|content|text|images|photos|logos?|assets)\b",
        r"\bcopy\s+and\s+(?:images|logos|photos|assets)\b",
        r"\b(?:we|i)\s+already\s+have\s+(?:the\s+)?(?:copy|content|logos?|photos?|images?|assets)\b",
    )
    if any(re.search(p, lowered) for p in patterns):
        return True
    return _has_confirmed_category_or_keyword(
        verified_reqs,
        ("responsibility",),
        ("copy", "content", "logo", "image", "photo", "asset", "supply", "provide"),
    )


def _has_done_criteria(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    if re.search(r"\b(?:acceptance\s+criteria|definition\s+of\s+done|revisions?\s+included|handover|sign[-\s]?off|uat)\b", lowered):
        return True
    return _has_confirmed_category_or_keyword(
        verified_reqs,
        ("done_criteria",),
        ("done", "acceptance", "handover", "revision", "sign-off", "testing"),
    )


def _has_budget_info(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    if re.search(r"(?:\$|₹|inr|usd|eur)\s*\d+|\b\d+[kK]\b|\bbudget\s+is\b", raw_text):
        return True
    return _has_confirmed_category_or_keyword(
        verified_reqs,
        ("constraint",),
        ("budget", "price", "cost", "$", "inr", "usd"),
    )


def _has_page_or_screen_scope(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    if re.search(r"\b\d+\s+pages?\b|\bsitemap\b|\blanding\s+page\b", lowered):
        return True
    # Multiple explicitly named pages (e.g., Home, Pricing, Case Studies)
    named_pages = re.findall(
        r"\b(?:home\s+page|product\s+overview|pricing\s+page|case\s+studies|about\s+page|contact\s+page|checkout\s+page|product\s+catalog)\b",
        lowered,
    )
    if len(named_pages) >= 2:
        return True
    return _has_confirmed_category_or_keyword(
        verified_reqs,
        ("deliverable", "feature"),
        ("pages", "sitemap"),
    )


def _needs_payment_gateway_clarification(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    """Returns True if satisfied (either payments not mentioned, or provider explicitly named)."""
    lowered = raw_text.lower()
    mentions_payments = any(
        kw in lowered for kw in ("payment", "payments", "checkout", "e-commerce", "ecommerce", "store", "subscription")
    )
    if not mentions_payments:
        return True
    providers = ("stripe", "razorpay", "paypal", "payu", "cashfree", "phonepe", "square", "shopify payments")
    return any(p in lowered for p in providers)


def _has_hosting_domain_clarity(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return any(
        kw in lowered
        for kw in ("domain", "hosting", "vercel", "netlify", "aws", "wordpress", "shopify", "webflow", "wix")
    )


def _has_design_handoff_format(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return any(kw in lowered for kw in ("figma", "sketch", "adobe xd", "prototype", "framer", "zeplin"))


def _has_design_screens_scope(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    if re.search(r"\b\d+\s+screens?\b", lowered):
        return True
    named_screens = re.findall(
        r"\b(?:onboarding|dashboard|analytics|login|profile|settings|checkout|home)\b",
        lowered,
    )
    return len(set(named_screens)) >= 2


def _has_design_brand_assets(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return any(kw in lowered for kw in ("brand guideline", "style guide", "design system", "color palette", "logo"))


def _has_design_breakpoints(raw_text: str, verified_reqs: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return any(kw in lowered for kw in ("ios", "android", "desktop", "tablet", "responsive", "mobile and web"))


def _has_print_dimensions(raw_text: str, _: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return bool(
        re.search(r"\b(?:a[3-6]|letter|legal|trifold|bi-fold|\d+\s*[x×]\s*\d+\s*(?:in|inch|inches|cm|mm|ft))\b", lowered)
    )


def _has_print_paper_gsm(raw_text: str, _: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return bool(re.search(r"\b\d{2,3}\s*gsm\b|\bart\s+card\b|\bvinyl\b", lowered))


def _has_print_artwork_readiness(raw_text: str, _: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return any(kw in lowered for kw in ("print-ready", "print ready", "cmyk", "bleed", "pdf", "coreldraw", "illustrator"))


def _has_print_quantity(raw_text: str, _: list[VerifiedRequirement]) -> bool:
    lowered = raw_text.lower()
    return bool(
        re.search(
            r"\b\d+\s+(?:[a-z-]+\s+){0,2}(?:copies|brochures?|standees?|flyers?|posters?|banners?|cards?|units?)\b",
            lowered,
        )
    )


_SHARED_RULES: tuple[ChecklistRule, ...] = (
    ChecklistRule(
        key="target_date",
        title="Target launch or delivery date",
        priority="high",
        reason="No concrete calendar date or bounded duration is stated in the request.",
        suggested_question="What exact calendar date or week do you need the final deliverable completed?",
        is_satisfied=_has_concrete_date,
    ),
    ChecklistRule(
        key="content_ownership",
        title="Content, copy, and asset ownership",
        priority="high",
        reason="It is unclear who will provide final copy, product photos, logos, or existing brand assets.",
        suggested_question="Will you provide all text copy, images, and brand assets, or do you need us to create them?",
        is_satisfied=_has_asset_ownership,
    ),
    ChecklistRule(
        key="done_criteria",
        title="Definition of done & revision limits",
        priority="medium",
        reason="No acceptance, testing, or revision rounds criteria are defined for final sign-off.",
        suggested_question="How many revision rounds should be included, and what confirms final sign-off/handover?",
        is_satisfied=_has_done_criteria,
    ),
    ChecklistRule(
        key="budget_range",
        title="Budget range or pricing approval",
        priority="medium",
        reason="No budget ceiling or pricing expectation was specified.",
        suggested_question="Do you have a target budget range for this project?",
        is_satisfied=_has_budget_info,
    ),
)

_DOMAIN_RULES: dict[ProjectDomain, tuple[ChecklistRule, ...]] = {
    "web_development": (
        ChecklistRule(
            key="page_count_sitemap",
            title="Exact page count & sitemap",
            priority="high",
            reason="The required pages or navigation structure are not explicitly enumerated.",
            suggested_question="Which exact pages do you need at launch (e.g., Home, Catalog, Product Detail, Cart, Checkout, Contact)?",
            is_satisfied=_has_page_or_screen_scope,
        ),
        ChecklistRule(
            key="payment_gateway",
            title="Payment gateway provider",
            priority="high",
            reason="Online payments/commerce is mentioned without specifying the provider (e.g., Razorpay, Stripe, PayPal).",
            suggested_question="Which payment gateway do you already have an account with or prefer (e.g., Razorpay, Stripe, PayPal)?",
            is_satisfied=_needs_payment_gateway_clarification,
        ),
        ChecklistRule(
            key="domain_hosting",
            title="Domain, hosting & platform preference",
            priority="medium",
            reason="Domain ownership, hosting setup, or preferred CMS/stack is not stated.",
            suggested_question="Do you already own a domain and hosting/CMS platform (e.g., Shopify, WordPress, custom), or should we set those up?",
            is_satisfied=_has_hosting_domain_clarity,
        ),
    ),
    "ui_ux_design": (
        ChecklistRule(
            key="screen_count",
            title="Exact screen count & user flows",
            priority="high",
            reason="Total number of screens or edge-case states (empty, error, loading) is not defined.",
            suggested_question="Roughly how many unique screens/flows should be included in the design scope?",
            is_satisfied=_has_design_screens_scope,
        ),
        ChecklistRule(
            key="brand_guidelines",
            title="Existing brand guidelines & typography",
            priority="high",
            reason="No mention of whether logo, color system, or brand guidelines already exist.",
            suggested_question="Do you have existing brand guidelines, colors, and logos we must follow, or should we propose a fresh visual system?",
            is_satisfied=_has_design_brand_assets,
        ),
        ChecklistRule(
            key="target_breakpoints",
            title="Target platforms & breakpoints (iOS / Android / Web)",
            priority="medium",
            reason="Target device dimensions or OS conventions (iOS, Android, responsive web) are omitted.",
            suggested_question="Should the screens follow iOS, Android, or cross-platform mobile conventions (and do you need desktop views)?",
            is_satisfied=_has_design_breakpoints,
        ),
        ChecklistRule(
            key="handoff_format",
            title="Design deliverable & developer handoff format",
            priority="low",
            reason="Not stated whether clickable prototypes or component tokens are required alongside source files.",
            suggested_question="Do you need an interactive clickable prototype and component spec in Figma alongside the final screens?",
            is_satisfied=_has_design_handoff_format,
        ),
    ),
    "print_editing": (
        ChecklistRule(
            key="print_dimensions",
            title="Exact physical dimensions & fold/orientation",
            priority="high",
            reason="Print size (e.g., A4, trifold, 6x3 ft standee) is missing; work stalls without exact dimensions.",
            suggested_question="What are the exact finished dimensions and fold format for each print item (e.g., A4 trifold, 6x3 ft standee)?",
            is_satisfied=_has_print_dimensions,
        ),
        ChecklistRule(
            key="paper_gsm_finish",
            title="Paper weight (GSM) & finish specification",
            priority="high",
            reason="Paper thickness (GSM) or exact material grade is not specified.",
            suggested_question="Which paper weight (e.g., 170 GSM vs 300 GSM art card) and lamination/finish do you prefer?",
            is_satisfied=_has_print_paper_gsm,
        ),
        ChecklistRule(
            key="artwork_readiness",
            title="Print-ready artwork, bleed & color mode (CMYK)",
            priority="high",
            reason="Not stated whether client is supplying print-ready CMYK PDFs with bleed or needs layout design.",
            suggested_question="Will you supply print-ready CMYK PDFs with bleed margins, or do you also need us to design the layout?",
            is_satisfied=_has_print_artwork_readiness,
        ),
        ChecklistRule(
            key="print_quantity",
            title="Exact print quantities per item",
            priority="medium",
            reason="Number of copies per deliverable is required before quoting or scheduling.",
            suggested_question="How many copies of each item do you need printed?",
            is_satisfied=_has_print_quantity,
        ),
    ),
    "general": (),
}


def detect_missing_decisions(
    indexed: IndexedRequest,
    domain: ProjectDomain,
    verified_reqs: Optional[list[VerifiedRequirement]] = None,
) -> list[MissingDecisionItem]:
    """
    Evaluate domain-specific and core project-decision checklists against both
    raw text signals and already-confirmed requirements.
    """
    reqs = verified_reqs or []
    rules = list(_DOMAIN_RULES.get(domain, ())) + list(_SHARED_RULES)
    missing: list[MissingDecisionItem] = []

    for rule in rules:
        if not rule.is_satisfied(indexed.raw_text, reqs):
            missing.append(
                MissingDecisionItem(
                    key=rule.key,
                    title=rule.title,
                    domain=domain,
                    priority=rule.priority,
                    reason=rule.reason,
                    suggested_question=rule.suggested_question,
                )
            )

    priority_order = {"high": 0, "medium": 1, "low": 2}
    missing.sort(key=lambda item: priority_order[item.priority])
    return missing
