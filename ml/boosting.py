"""Optional XGBoost estimator with weighting local to every fit."""
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier


class FoldWeightedXGBClassifier(XGBClassifier):
    def fit(self, X, y, *, sample_weight=None, **kwargs):
        weights = compute_sample_weight(class_weight="balanced", y=y)
        if sample_weight is not None:
            weights *= sample_weight
        return super().fit(X, y, sample_weight=weights, **kwargs)
