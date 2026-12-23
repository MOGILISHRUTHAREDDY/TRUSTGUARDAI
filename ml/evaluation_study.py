"""Aggregate-only operating point and uncertainty analysis on verified holdouts."""
import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve

from ml.training import SEED, THRESHOLD

BOOTSTRAPS = 500
THRESHOLDS = (0.1, 0.2, 0.35, 0.5, 0.65, 0.75, 0.9)


def confusion(labels, scores, threshold):
    predicted = scores >= threshold
    return (
        labels * predicted,
        (1 - labels) * predicted,
        labels * ~predicted,
        (1 - labels) * ~predicted,
    )


def operating_points(labels, scores, groups):
    _, group_index = np.unique(groups, return_inverse=True)
    group_count = int(group_index.max()) + 1
    rng = np.random.default_rng(SEED)
    group_sizes = np.bincount(group_index)
    brier = np.bincount(group_index, weights=(scores - labels) ** 2)
    tp, fp, fn, _ = (np.bincount(group_index, weights=cell) for cell in confusion(labels, scores, THRESHOLD))
    draws = rng.multinomial(group_count, np.full(group_count, 1 / group_count), size=BOOTSTRAPS)
    numerator = 2 * (draws @ tp)
    denominator = numerator + draws @ (fp + fn)
    f1 = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator > 0)
    briers = (draws @ brier) / (draws @ group_sizes)
    ap = []
    for draw in draws:
        weights = draw[group_index]
        if np.dot(weights, labels) > 0:
            ap.append(average_precision_score(labels[weights > 0], scores[weights > 0],
                                              sample_weight=weights[weights > 0]))
    intervals = {metric: np.quantile(values, [0.025, 0.975]).round(6).tolist()
                 for metric, values in (("f1", f1), ("brier", briers), ("average_precision", ap))}
    precision, recall, _ = precision_recall_curve(labels, scores)
    # Preserve order and both endpoints. The displayed curve is downsampled.
    indices = np.unique(np.linspace(0, len(precision) - 1, min(101, len(precision)), dtype=int))
    points = []
    for threshold in THRESHOLDS:
        tp_count, fp_count, fn_count, tn_count = (int(cell.sum()) for cell in confusion(labels, scores, threshold))
        points.append({"threshold": threshold, "precision": tp_count / max(1, tp_count + fp_count),
                       "recall": tp_count / max(1, tp_count + fn_count), "fp": fp_count, "fn": fn_count,
                       "tp": tp_count, "tn": tn_count})
    return {
        "intervals": intervals, "groups": group_count, "bootstrap_replicates": BOOTSTRAPS,
        "thresholds": points,
        "curve": [{"recall": round(float(recall[i]), 5), "precision": round(float(precision[i]), 5)} for i in indices],
    }
