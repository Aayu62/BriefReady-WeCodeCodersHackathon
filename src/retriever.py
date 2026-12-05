"""Stage 4: Hybrid evidence retrieval using exact span matching for short inputs and FAISS for longer briefs."""

from __future__ import annotations

import os
import re
from typing import Literal, Optional

import faiss
import numpy as np
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer

from src.schemas import IndexedRequest, SentenceSegment, VerifiedRequirement


RetrievalMode = Literal["span", "faiss_gemini", "faiss_tfidf"]


class RetrievedPassage(BaseModel):
    """Candidate source passage returned by hybrid evidence retrieval."""

    segment_index: int = Field(ge=0)
    text: str
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    score: float
    retrieval_mode: RetrievalMode


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class HybridEvidenceRetriever:
    """
    Retrieves candidate source passages from an `IndexedRequest`.

    - Short messages (`<= short_segment_threshold` segments) use fast deterministic
      token/span scoring.
    - Multi-paragraph briefs use `faiss.IndexFlatIP` with Gemini embeddings
      (`gemini-embedding-001`) when an API key is available, or TF-IDF vectors
      inside FAISS as a deterministic offline fallback.
    """

    def __init__(
        self,
        indexed: IndexedRequest,
        api_key: Optional[str] = None,
        force_faiss: bool = False,
        short_segment_threshold: int = 4,
    ) -> None:
        self.indexed = indexed
        self.segments: list[SentenceSegment] = indexed.segments
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.mode: RetrievalMode = "span"
        self._faiss_index: Optional[faiss.IndexFlatIP] = None
        self._vectorizer: Optional[TfidfVectorizer] = None

        if not self.segments:
            return

        if len(self.segments) > short_segment_threshold or force_faiss:
            if self.api_key:
                try:
                    self._build_gemini_faiss_index()
                    self.mode = "faiss_gemini"
                    return
                except Exception:
                    # Fall back gracefully to deterministic FAISS TF-IDF
                    pass
            self._build_tfidf_faiss_index()
            self.mode = "faiss_tfidf"

    def _build_gemini_faiss_index(self) -> None:
        from google import genai

        client = genai.Client(api_key=self.api_key)
        texts = [seg.text for seg in self.segments]
        response = client.models.embed_content(
            model="gemini-embedding-001",
            contents=texts,
        )
        vectors = np.array([emb.values for emb in response.embeddings], dtype="float32")
        faiss.normalize_L2(vectors)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        self._faiss_index = index

    def _build_tfidf_faiss_index(self) -> None:
        texts = [seg.text for seg in self.segments]
        self._vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            lowercase=True,
            sublinear_tf=True,
        )
        matrix = self._vectorizer.fit_transform(texts).toarray().astype("float32")
        if matrix.shape[1] == 0:
            return
        faiss.normalize_L2(matrix)
        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(matrix)
        self._faiss_index = index

    def retrieve(self, query: str, top_k: int = 3) -> list[RetrievedPassage]:
        """Return up to `top_k` ranked source segments matching `query`."""
        if not self.segments or not query.strip():
            return []

        k = min(top_k, len(self.segments))

        if self.mode == "faiss_gemini" and self._faiss_index is not None:
            try:
                from google import genai

                client = genai.Client(api_key=self.api_key)
                response = client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=[query],
                )
                q_vec = np.array([response.embeddings[0].values], dtype="float32")
                faiss.normalize_L2(q_vec)
                scores, indices = self._faiss_index.search(q_vec, k)
                return self._format_faiss_hits(scores[0], indices[0], "faiss_gemini")
            except Exception:
                # Re-index on TF-IDF if Gemini embedding fails mid-run
                self._build_tfidf_faiss_index()
                self.mode = "faiss_tfidf"

        if self.mode == "faiss_tfidf" and self._faiss_index is not None and self._vectorizer is not None:
            q_vec = self._vectorizer.transform([query]).toarray().astype("float32")
            if q_vec.shape[1] > 0:
                faiss.normalize_L2(q_vec)
                scores, indices = self._faiss_index.search(q_vec, k)
                return self._format_faiss_hits(scores[0], indices[0], "faiss_tfidf")

        return self._retrieve_span(query, k)

    def _format_faiss_hits(
        self,
        scores: np.ndarray,
        indices: np.ndarray,
        mode: RetrievalMode,
    ) -> list[RetrievedPassage]:
        hits: list[RetrievedPassage] = []
        for score, idx in zip(scores, indices):
            if int(idx) < 0 or int(idx) >= len(self.segments):
                continue
            seg = self.segments[int(idx)]
            hits.append(
                RetrievedPassage(
                    segment_index=seg.index,
                    text=seg.text,
                    start_char=seg.start_char,
                    end_char=seg.end_char,
                    score=round(float(score), 4),
                    retrieval_mode=mode,
                )
            )
        return hits

    def _retrieve_span(self, query: str, k: int) -> list[RetrievedPassage]:
        q_tokens = _tokenize(query)
        q_lower = query.lower().strip()
        scored: list[tuple[float, SentenceSegment]] = []

        for seg in self.segments:
            seg_tokens = _tokenize(seg.text)
            overlap = len(q_tokens & seg_tokens)
            denom = max(len(q_tokens), 1)
            score = overlap / denom
            if q_lower and q_lower in seg.text.lower():
                score += 1.0
            scored.append((score, seg))

        scored.sort(key=lambda pair: (-pair[0], pair[1].index))
        return [
            RetrievedPassage(
                segment_index=seg.index,
                text=seg.text,
                start_char=seg.start_char,
                end_char=seg.end_char,
                score=round(float(score), 4),
                retrieval_mode="span",
            )
            for score, seg in scored[:k]
        ]


def enrich_requirements_with_retrieval(
    verified_reqs: list[VerifiedRequirement],
    retriever: HybridEvidenceRetriever,
    top_k: int = 2,
) -> list[VerifiedRequirement]:
    """
    Ensure non-Missing requirements (especially unverified/downgraded items)
    carry candidate passage indices from the hybrid retriever for human review.
    """
    enriched: list[VerifiedRequirement] = []
    for req in verified_reqs:
        if req.classification == "Missing" or req.retrieved_passage_indices:
            enriched.append(req)
            continue

        query = f"{req.title} {req.verbatim_quote or ''}".strip()
        hits = retriever.retrieve(query, top_k=top_k)
        indices = [h.segment_index for h in hits if h.score > 0]
        enriched.append(
            req.model_copy(update={"retrieved_passage_indices": indices})
        )
    return enriched
