"""Popularity-normalized MovieLens taste factors for CineAI's hybrid ranker."""
from __future__ import annotations

import numpy as np
from sklearn.decomposition import TruncatedSVD
from threadpoolctl import threadpool_limits


class LatentTaste:
    """Project a profile onto a small subspace shared by highly rated films."""

    def __init__(self, approvals, counts, *, vectors=None):
        if vectors is not None:
            self.vectors = vectors
            return
        dimensions = min(16, *approvals.shape)
        self.vectors = np.zeros((approvals.shape[1], 0), dtype=np.float32)
        if dimensions >= 2 and approvals.nnz:
            # Common items contribute less to the fit. The offset stops small
            # samples from receiving a disproportionate weight.
            normalized = approvals.multiply(1 / np.sqrt(counts + 5))
            model = TruncatedSVD(n_components=dimensions, random_state=42, n_iter=8)
            with threadpool_limits(limits=2, user_api="blas"):
                model.fit(normalized)
            tolerance = max(approvals.shape) * np.finfo(model.components_.dtype).eps
            stable = model.singular_values_ > tolerance * model.singular_values_[0]
            self.vectors = np.ascontiguousarray(model.components_[stable].T)

    def score(self, anchors, strengths):
        preference = np.einsum("ij,i->j", self.vectors[anchors], strengths)
        return np.einsum("ij,j->i", self.vectors, preference) / max(1., np.linalg.norm(strengths))

    def strongest_positive(self, candidate, anchors, strengths):
        contributions = (self.vectors[anchors] @ self.vectors[candidate]) * strengths
        contributions = np.where(strengths > 0, contributions, 0.)
        best = np.argmax(contributions)
        return anchors[best] if contributions[best] > 0 else None
