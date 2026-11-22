"""A small gradient-boosted tree classifier in numpy (logistic loss, Newton leaves): fitted here, evaluated in the
module by the same walk (trees as flat lists: [feature, threshold, left, right, value])."""
import numpy as np


def _best_split(X, g, h, idx, min_leaf, lam):
    G, H = g[idx].sum(), h[idx].sum()
    base = G * G / (H + lam)
    best = (0.0, None, None)
    for f in range(X.shape[1]):
        v = X[idx, f]
        order = np.argsort(v, kind="stable")
        vs = v[order]
        gs = np.cumsum(g[idx][order])
        hs = np.cumsum(h[idx][order])
        n = len(idx)
        cand = np.arange(min_leaf, n - min_leaf + 1)
        if len(cand) == 0:
            continue
        cand = cand[vs[cand - 1] < vs[np.minimum(cand, n - 1)]]
        if len(cand) == 0:
            continue
        GL, HL = gs[cand - 1], hs[cand - 1]
        GR, HR = G - GL, H - HL
        gain = GL * GL / (HL + lam) + GR * GR / (HR + lam) - base
        k = int(np.argmax(gain))
        if gain[k] > best[0]:
            c = cand[k]
            best = (float(gain[k]), f, float((vs[c - 1] + vs[c]) / 2))
    return best


def _tree(X, g, h, idx, depth, min_leaf, lam, nodes):
    me = len(nodes)
    nodes.append(None)
    gain, f, thr = _best_split(X, g, h, idx, min_leaf, lam) if depth > 0 else (0.0, None, None)
    if f is None or gain <= 1e-9:
        nodes[me] = [-1, 0.0, -1, -1, float(g[idx].sum() / (h[idx].sum() + lam))]
        return me
    left = idx[X[idx, f] <= thr]
    right = idx[X[idx, f] > thr]
    nodes[me] = [f, thr, 0, 0, 0.0]
    nodes[me][2] = _tree(X, g, h, left, depth - 1, min_leaf, lam, nodes)
    nodes[me][3] = _tree(X, g, h, right, depth - 1, min_leaf, lam, nodes)
    return me


def fit(X, y, w=None, trees=200, depth=3, lr=0.1, min_leaf=8, lam=1.0):
    X = np.asarray(X, np.float64)
    y = np.asarray(y, np.float64)
    w = np.ones(len(y)) if w is None else np.asarray(w, np.float64)
    p0 = np.clip((y * w).sum() / w.sum(), 1e-3, 1 - 1e-3)
    base = float(np.log(p0 / (1 - p0)))
    F = np.full(len(y), base)
    model = {"base": base, "lr": lr, "trees": []}
    idx = np.arange(len(y))
    for _ in range(trees):
        p = 1 / (1 + np.exp(-F))
        g = (y - p) * w
        h = np.maximum(p * (1 - p), 1e-6) * w
        nodes = []
        _tree(X, g, h, idx, depth, min_leaf, lam, nodes)
        model["trees"].append(nodes)
        F += lr * predict_raw_tree(nodes, X)
    return model


def predict_raw_tree(nodes, X):
    """The tree's leaf values for every row of X (vectorised walk; the same answers as walking one row at a time)."""
    arr = np.asarray(nodes, np.float64)
    feat, thr = arr[:, 0].astype(int), arr[:, 1]
    left, right, value = arr[:, 2].astype(int), arr[:, 3].astype(int), arr[:, 4]
    k = np.zeros(len(X), int)
    rows = np.arange(len(X))
    for _ in range(64):
        f = feat[k]
        inner = f >= 0
        if not inner.any():
            break
        go_left = np.zeros(len(X), bool)
        go_left[inner] = X[rows[inner], f[inner]] <= thr[k[inner]]
        k = np.where(inner, np.where(go_left, left[k], right[k]), k)
    return value[k]


def predict(model, X):
    X = np.asarray(X, np.float64)
    F = np.full(len(X), model["base"])
    for nodes in model["trees"]:
        F += model["lr"] * predict_raw_tree(nodes, X)
    return 1 / (1 + np.exp(-F))
