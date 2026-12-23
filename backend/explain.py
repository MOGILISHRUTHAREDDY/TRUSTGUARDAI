"""Reference-based attributions with a fixed budget for candidate models."""
from math import comb

import numpy as np
from scipy.sparse import issparse, vstack
from scipy.special import logit


def attribution(names, contributions, baseline, margin, method):
    ranked = sorted(zip(names, contributions), key=lambda item: abs(item[1]), reverse=True)
    displayed = [{"feature": str(name), "contribution": round(float(amount), 5)}
                 for name, amount in ranked[:10] if abs(amount) > 1e-5]
    return {
        "explanation_method": method,
        "explanation": displayed,
        "explanation_baseline": float(baseline),
        "explanation_margin": float(margin),
        "explanation_remainder": float(margin - baseline - sum(item["contribution"] for item in displayed)),
    }


def coalitions(group_count):
    return (np.arange(1 << group_count)[:, None] & (1 << np.arange(group_count))) != 0


def grouped_attribution(names, scores, method):
    """Compute exact Shapley values of the specified group-masking game."""
    count = len(names)
    contributions = np.zeros(count)
    for group in range(count):
        bit = 1 << group
        for subset in range(1 << count):
            if not subset & bit:
                weight = 1 / (count * comb(count - 1, subset.bit_count()))
                contributions[group] += weight * (scores[subset | bit] - scores[subset])
    return attribution(names, contributions, scores[0], scores[-1], method)


def explain_tabular(preprocessor, classifier, row):
    sparse = issparse(row)
    values = row.data if sparse else row[0]
    columns = row.indices if sparse else np.arange(row.shape[1])
    names = preprocessor.get_feature_names_out()[columns]
    ranked = np.argsort(-np.abs(values), kind="stable")
    groups = [ranked[i:i + 1] for i in range(min(4, len(ranked)))]
    labels = [str(names[group[0]]) for group in groups]
    if len(ranked) > 4:
        groups.append(ranked[4:])
        labels.append("Other input features")
    membership = np.empty(len(columns), dtype=int)
    for group, positions in enumerate(groups):
        membership[positions] = group
    masks = coalitions(len(groups))[:, membership]
    if sparse:
        samples = []
        for mask in masks:
            sample = row.copy()
            sample.data[~mask] = 0
            sample.eliminate_zeros()
            samples.append(sample)
        batch = vstack(samples, format="csr")
    else:
        batch = row * masks
    scores = logit(np.clip(classifier.predict_proba(batch)[:, 1], 1e-6, 1 - 1e-6))
    return grouped_attribution(labels, scores, "Grouped SHAP vs. zero transformed features (clipped log-odds)")
