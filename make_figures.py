"""Draw the pictures used in README.md: graphs, charts, 3D diagrams and 360-degree rotating GIFs.

    python make_figures.py                  # write every picture into this folder
    python make_figures.py --out pictures   # ... into another folder
    python make_figures.py --only ex1 ex8   # only the pictures whose name contains one of these words
    python make_figures.py --quick          # few frames, small size, no notebook run (used by the tests)

Everything is computed from the data files in this repository (the course data for ex1 to ex8) or from the
plain arithmetic in coolprop_seasonal.lifecycle_cost, so nothing needs CoolProp. The ex1 to ex8 pictures are
drawn by the small numpy/scipy/scikit-learn routines below, not by the notebooks; each routine is checked in
test_make_figures.py against the course's published answer (for example ex1 theta = [-3.6303, 1.1664]).
Input values that are only illustrative (the lifetime-cost examples) are said so in the picture's title.
Needs: numpy, scipy, matplotlib, Pillow, scikit-learn (see requirements-ml.txt).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import scipy.io
from PIL import Image
from scipy import optimize

HERE = Path(__file__).resolve().parent
BG, PANEL, FG, GRID = "#0d1117", "#161b22", "#c9d1d9", "#30363d"
BLUE, ORANGE, GREEN, RED, GOLD = "#58a6ff", "#f0883e", "#3fb950", "#f85149", "#e3b341"

# every file this script writes, in README order (the tests check this list)
OUTPUTS = [
    "fig_ex1_regression.png", "rot360_ex1_cost_surface.gif",
    "fig_ex2_logistic.png", "fig_ex2_regularised.png",
    "fig_ex3_digits.png", "fig_ex3_confusion.png", "fig_ex4_hidden_units.png",
    "fig_ex5_curves.png", "fig_ex6_svm.png",
    "fig_ex7_bird.png", "fig_ex7_pca.png", "rot360_ex7_rgb_clusters.gif",
    "fig_ex8_anomaly.png", "rot360_ex8_gaussian.gif",
    "rot360_lifecycle_surface.gif", "fig_lifecycle_cumulative.png",
    "fig_known_answers.png",
]


# ----------------------------------------------------------------------------- style and helpers
def style(dpi=110):
    plt.rcParams.update({
        "figure.facecolor": BG, "axes.facecolor": PANEL, "savefig.facecolor": BG, "savefig.dpi": dpi,
        "axes.edgecolor": GRID, "axes.labelcolor": FG, "text.color": FG, "xtick.color": FG, "ytick.color": FG,
        "grid.color": GRID, "axes.grid": True, "grid.alpha": 0.6, "axes.titlesize": 11, "axes.labelsize": 9,
        "legend.facecolor": PANEL, "legend.edgecolor": GRID, "font.size": 9, "figure.dpi": 80,
    })


def dark3d(ax):
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color((0.09, 0.11, 0.13, 1.0))
        axis._axinfo["grid"]["color"] = GRID


def save(fig, out: Path, name: str):
    fig.savefig(out / name, bbox_inches="tight")
    plt.close(fig)
    return name


def rotate_gif(fig, ax, path: Path, frames=48, elev=25.0, fps=16, start=-60.0):
    """Turn a 3D axes through a full 360 degrees and write an endlessly looping GIF."""
    images = []
    for i in range(frames):
        ax.view_init(elev=elev, azim=start + 360.0 * i / frames)
        fig.canvas.draw()
        rgba = np.asarray(fig.canvas.buffer_rgba())
        images.append(Image.fromarray(rgba[:, :, :3]).quantize(colors=200, dither=Image.Dither.NONE))
    images[0].save(path, save_all=True, append_images=images[1:], duration=int(1000 / fps), loop=0, optimize=True)
    plt.close(fig)
    return path.name


def load_txt(name):
    return np.loadtxt(HERE / name, delimiter=",")


def load_mat(name):
    return scipy.io.loadmat(HERE / name)


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


# ----------------------------------------------------------------------------- ex1: linear regression
def ex1_fit(alpha=0.01, iterations=1500):
    """Gradient descent on ex1data1.txt. Returns theta, the cost history and the data."""
    d = load_txt("ex1data1.txt")
    x, y = d[:, 0], d[:, 1]
    X = np.column_stack([np.ones_like(x), x])
    theta = np.zeros(2)
    hist, path = [], [theta.copy()]
    for _ in range(iterations):
        hist.append(np.sum((X @ theta - y) ** 2) / (2 * len(y)))
        theta = theta - alpha / len(y) * X.T @ (X @ theta - y)
        path.append(theta.copy())
    return theta, np.array(hist), (x, y, X), np.array(path)


def fig_ex1(out, q):
    theta, hist, (x, y, X), _ = ex1_fit()
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4))
    a.scatter(x, y, s=18, c=BLUE, alpha=0.8, label="training data")
    xs = np.linspace(x.min(), x.max(), 50)
    a.plot(xs, theta[0] + theta[1] * xs, c=ORANGE, lw=2, label=f"fit: {theta[0]:.2f} + {theta[1]:.2f} x")
    a.set(xlabel="city population (10 000s)", ylabel="profit ($10 000s)", title="ex1: linear regression"); a.legend()
    b.plot(hist, c=GREEN, lw=2)
    b.set(xlabel="iteration", ylabel="cost J(theta)", title="gradient descent (alpha = 0.01)")
    return save(fig, out, "fig_ex1_regression.png")


def gif_ex1_surface(out, q):
    theta, _, (x, y, X), path = ex1_fit()
    t0, t1 = np.linspace(-10, 10, 40), np.linspace(-1, 4, 40)
    T0, T1 = np.meshgrid(t0, t1)
    J = np.array([[np.sum((X @ np.array([a, b]) - y) ** 2) / (2 * len(y)) for a in t0] for b in t1])
    fig = plt.figure(figsize=(6.4, 5.2)); ax = fig.add_subplot(projection="3d"); dark3d(ax)
    ax.plot_surface(T0, T1, J, cmap="viridis", alpha=0.85, edgecolor="none")
    pj = np.array([np.sum((X @ p - y) ** 2) / (2 * len(y)) for p in path[::10]])
    ax.plot(path[::10, 0], path[::10, 1], pj, c=ORANGE, lw=3, label="gradient descent path")
    ax.scatter(*theta, np.sum((X @ theta - y) ** 2) / (2 * len(y)), c=RED, s=60, label="minimum", depthshade=False)
    ax.set(xlabel="theta0", ylabel="theta1", zlabel="J", title="ex1: cost surface J(theta0, theta1)")
    ax.legend(loc="upper left", fontsize=7)
    return rotate_gif(fig, ax, out / "rot360_ex1_cost_surface.gif", frames=6 if q else 48)


# ----------------------------------------------------------------------------- ex2: logistic regression
def logistic_fit(X, y, lam=0.0):
    m, n = X.shape
    reg = np.r_[0.0, np.ones(n - 1)] * lam

    def cost(t):
        h = np.clip(sigmoid(X @ t), 1e-12, 1 - 1e-12)
        return -(y @ np.log(h) + (1 - y) @ np.log(1 - h)) / m + reg @ (t ** 2) / (2 * m)

    def grad(t):
        return X.T @ (sigmoid(X @ t) - y) / m + reg * t / m
    res = optimize.minimize(cost, np.zeros(n), jac=grad, method="BFGS", options={"maxiter": 2000})
    return res.x, res.fun


def map_feature(x1, x2, degree=6):
    cols = [np.ones_like(x1)]
    for i in range(1, degree + 1):
        for j in range(i + 1):
            cols.append(x1 ** (i - j) * x2 ** j)
    return np.column_stack(cols)


def ex2_admission():
    d = load_txt("ex2data1.txt")
    X = np.column_stack([np.ones(len(d)), d[:, :2]])
    theta, cost = logistic_fit(X, d[:, 2])
    return theta, cost, d


def fig_ex2_logistic(out, q):
    theta, cost, d = ex2_admission()
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4))
    ok = d[:, 2] == 1
    a.scatter(d[ok, 0], d[ok, 1], c=GREEN, s=20, label="admitted"); a.scatter(d[~ok, 0], d[~ok, 1], c=RED, s=20, label="not admitted")
    xs = np.array([d[:, 0].min() - 2, d[:, 0].max() + 2])
    a.plot(xs, -(theta[0] + theta[1] * xs) / theta[2], c=GOLD, lw=2, label="decision boundary")
    a.set(xlabel="exam 1 score", ylabel="exam 2 score", title=f"ex2: logistic regression (cost {cost:.3f})"); a.legend()
    g1, g2 = np.meshgrid(np.linspace(30, 100, 120), np.linspace(30, 100, 120))
    p = sigmoid(theta[0] + theta[1] * g1 + theta[2] * g2)
    c = b.contourf(g1, g2, p, levels=np.linspace(0, 1, 11), cmap="coolwarm_r", alpha=0.9)
    b.scatter(d[ok, 0], d[ok, 1], c="white", s=10, edgecolors=GREEN); b.scatter(d[~ok, 0], d[~ok, 1], c="black", s=10, edgecolors=RED)
    b.grid(False); fig.colorbar(c, ax=b, label="probability of admission"); b.set(xlabel="exam 1 score", ylabel="exam 2 score", title="predicted probability")
    return save(fig, out, "fig_ex2_logistic.png")


def fig_ex2_regularised(out, q):
    d = load_txt("ex2data2.txt")
    X = map_feature(d[:, 0], d[:, 1]); y = d[:, 2]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    g1, g2 = np.meshgrid(np.linspace(-1, 1.5, 150), np.linspace(-1, 1.5, 150))
    G = map_feature(g1.ravel(), g2.ravel())
    for ax, lam in zip(axes, (0.0, 1.0, 100.0)):
        theta, _ = logistic_fit(X, y, lam)
        acc = np.mean((sigmoid(X @ theta) >= 0.5) == y) * 100
        ax.scatter(d[y == 1, 0], d[y == 1, 1], c=GREEN, s=18); ax.scatter(d[y == 0, 0], d[y == 0, 1], c=RED, s=18)
        ax.contour(g1, g2, (G @ theta).reshape(g1.shape), levels=[0], colors=[GOLD], linewidths=2)
        ax.set(title=f"lambda = {lam:g}: training accuracy {acc:.1f} %", xlabel="microchip test 1", ylabel="microchip test 2")
    fig.suptitle("ex2: regularisation (degree-6 features) - too little overfits, too much underfits", y=1.02)
    return save(fig, out, "fig_ex2_regularised.png")


# ----------------------------------------------------------------------------- ex3 / ex4: digits and the network
def digit_tile(rows, side=20):
    return rows.reshape(side, side).T


def tile_grid(images, n_rows, n_cols, side=20, pad=1):
    canvas = np.ones((n_rows * (side + pad) + pad, n_cols * (side + pad) + pad)) * images.min()
    for k, img in enumerate(images[: n_rows * n_cols]):
        r, c = divmod(k, n_cols)
        canvas[pad + r * (side + pad): pad + r * (side + pad) + side, pad + c * (side + pad): pad + c * (side + pad) + side] = digit_tile(img, side)
    return canvas


def fig_ex3_digits(out, q):
    X = load_mat("ex3data1.mat")["X"]
    idx = np.random.RandomState(0).choice(len(X), 100, replace=False)
    fig = plt.figure(figsize=(6, 6)); ax = fig.add_subplot()
    ax.imshow(tile_grid(X[idx], 10, 10), cmap="gray"); ax.axis("off"); ax.grid(False)
    ax.set_title("ex3: 100 random handwritten digits out of 5 000 (20 x 20 pixels)")
    return save(fig, out, "fig_ex3_digits.png")


def network_predictions():
    """Forward pass with the weights supplied by the course (ex3weights.mat). Labels are 1..10, 10 = digit 0."""
    data, w = load_mat("ex3data1.mat"), load_mat("ex3weights.mat")
    X, y = data["X"], data["y"].ravel()
    a2 = sigmoid(np.column_stack([np.ones(len(X)), X]) @ w["Theta1"].T)
    a3 = sigmoid(np.column_stack([np.ones(len(X)), a2]) @ w["Theta2"].T)
    return a3.argmax(axis=1) + 1, y


def fig_ex3_confusion(out, q):
    pred, y = network_predictions()
    cm = np.zeros((10, 10), int)
    for t, p in zip(y, pred):
        cm[t % 10, p % 10] += 1                        # label 10 means digit 0
    acc = np.mean(pred == y) * 100
    fig = plt.figure(figsize=(6.2, 5.4)); ax = fig.add_subplot()
    im = ax.imshow(np.log10(cm + 1), cmap="magma"); ax.grid(False)
    for i in range(10):
        for j in range(10):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=7, color="white" if cm[i, j] < 300 else "black")
    ax.set(xticks=range(10), yticks=range(10), xlabel="predicted digit", ylabel="true digit",
           title=f"ex3: the course's 3-layer network, accuracy {acc:.1f} %")
    fig.colorbar(im, label="log10(count + 1)")
    return save(fig, out, "fig_ex3_confusion.png")


def fig_ex4_hidden(out, q):
    t1 = load_mat("ex3weights.mat")["Theta1"][:, 1:]
    fig = plt.figure(figsize=(5.6, 5.8)); ax = fig.add_subplot()
    ax.imshow(tile_grid(t1, 5, 5), cmap="gray"); ax.axis("off"); ax.grid(False)
    ax.set_title("ex4: what each of the 25 hidden units responds to\n(first-layer weights drawn as 20 x 20 images)")
    return save(fig, out, "fig_ex4_hidden_units.png")


# ----------------------------------------------------------------------------- ex5: bias and variance
def ridge(X, y, lam):
    reg = lam * np.eye(X.shape[1]); reg[0, 0] = 0.0
    return np.linalg.solve(X.T @ X + reg, X.T @ y)


def err(X, y, theta):
    return np.sum((X @ theta - y) ** 2) / (2 * len(y))


def poly(x, degree=8):
    return np.column_stack([x ** k for k in range(1, degree + 1)])


def fig_ex5(out, q):
    d = load_mat("ex5data1.mat")
    X, y, Xv, yv = d["X"].ravel(), d["y"].ravel(), d["Xval"].ravel(), d["yval"].ravel()
    A, Av = np.column_stack([np.ones_like(X), X]), np.column_stack([np.ones_like(Xv), Xv])
    tr, va = [], []
    for m in range(1, len(y) + 1):
        th = ridge(A[:m], y[:m], 0.0)
        tr.append(err(A[:m], y[:m], th)); va.append(err(Av, yv, th))
    P = poly(X); mu, sd = P.mean(0), P.std(0, ddof=1)                      # the course scales with the training set
    Pn = np.column_stack([np.ones_like(X), (P - mu) / sd]); Pv = np.column_stack([np.ones_like(Xv), (poly(Xv) - mu) / sd])
    lams = [0, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10]
    vt, vv = [], []
    for lam in lams:
        th = ridge(Pn, y, lam); vt.append(err(Pn, y, th)); vv.append(err(Pv, yv, th))
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4))
    a.plot(range(1, len(y) + 1), tr, c=BLUE, lw=2, label="training error"); a.plot(range(1, len(y) + 1), va, c=ORANGE, lw=2, label="validation error")
    a.set(xlabel="training set size", ylabel="error", title="ex5: learning curves, straight line (high bias)"); a.legend()
    b.plot(lams, vt, c=BLUE, lw=2, marker="o", ms=4, label="training error"); b.plot(lams, vv, c=ORANGE, lw=2, marker="o", ms=4, label="validation error")
    best = lams[int(np.argmin(vv))]
    b.axvline(best, c=GREEN, ls="--", label=f"best lambda = {best:g}")
    b.set_xscale("symlog", linthresh=1e-3)
    b.set(xlabel="lambda", ylabel="error", title="validation curve, degree-8 polynomial"); b.legend()
    return save(fig, out, "fig_ex5_curves.png")


# ----------------------------------------------------------------------------- ex6: support vector machines
def fig_ex6(out, q):
    from sklearn.svm import SVC
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    d1 = load_mat("ex6data1.mat"); d2 = load_mat("ex6data2.mat")
    def panel(ax, X, y, clf, title):
        lo, hi = X.min(0) - 0.1 * np.ptp(X, 0), X.max(0) + 0.1 * np.ptp(X, 0)
        g1, g2 = np.meshgrid(np.linspace(lo[0], hi[0], 200), np.linspace(lo[1], hi[1], 200))
        z = clf.decision_function(np.column_stack([g1.ravel(), g2.ravel()])).reshape(g1.shape)
        ax.contourf(g1, g2, z, levels=[z.min(), 0, z.max()], colors=[RED, BLUE], alpha=0.18)
        ax.contour(g1, g2, z, levels=[0], colors=[GOLD], linewidths=2)
        ax.scatter(X[y == 1, 0], X[y == 1, 1], c=BLUE, s=14); ax.scatter(X[y == 0, 0], X[y == 0, 1], c=RED, s=14)
        ax.set_title(title, fontsize=10)
    y1 = d1["y"].ravel()
    for ax, c in zip(axes[:2], (1, 100)):
        clf = SVC(kernel="linear", C=c).fit(d1["X"], y1)
        panel(ax, d1["X"], y1, clf, f"ex6: linear kernel, C = {c}")
    y2 = d2["y"].ravel(); sigma = 0.1
    clf = SVC(kernel="rbf", C=1.0, gamma=1 / (2 * sigma ** 2)).fit(d2["X"], y2)
    panel(axes[2], d2["X"], y2, clf, f"ex6: Gaussian kernel (sigma = {sigma}), training accuracy {clf.score(d2['X'], y2) * 100:.1f} %")
    return save(fig, out, "fig_ex6_svm.png")


# ----------------------------------------------------------------------------- ex7: k-means and PCA
def kmeans(P, k, iterations=15, seed=0):
    rng = np.random.RandomState(seed)
    cent = P[rng.choice(len(P), k, replace=False)].copy()
    for _ in range(iterations):
        idx = ((P[:, None, :] - cent[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            if np.any(idx == j):
                cent[j] = P[idx == j].mean(0)
    idx = ((P[:, None, :] - cent[None]) ** 2).sum(-1).argmin(1)
    return cent, idx


def bird_clusters():
    A = np.asarray(Image.open(HERE / "bird_small.png").convert("RGB"), float) / 255.0
    P = A.reshape(-1, 3)
    cent, idx = kmeans(P, 16)
    return A, P, cent, idx


def fig_ex7_bird(out, q):
    A, P, cent, idx = bird_clusters()
    fig, (a, b) = plt.subplots(1, 2, figsize=(8, 4.2))
    a.imshow(A); a.set_title("original: 16 384 pixels, many colours"); b.imshow(cent[idx].reshape(A.shape)); b.set_title("k-means, 16 colours")
    for ax in (a, b):
        ax.axis("off"); ax.grid(False)
    fig.suptitle("ex7: image compression with k-means", y=0.99)
    return save(fig, out, "fig_ex7_bird.png")


def gif_ex7_clusters(out, q):
    A, P, cent, idx = bird_clusters()
    sub = np.random.RandomState(1).choice(len(P), 2500, replace=False)
    fig = plt.figure(figsize=(6.4, 5.2)); ax = fig.add_subplot(projection="3d"); dark3d(ax)
    ax.scatter(*P[sub].T, c=np.clip(cent[idx[sub]], 0, 1), s=6, alpha=0.7, depthshade=False)
    ax.scatter(*cent.T, c=np.clip(cent, 0, 1), s=140, edgecolors="white", linewidths=1.2, label="16 centroids", depthshade=False)
    ax.set(xlabel="red", ylabel="green", zlabel="blue", xlim=(0, 1), ylim=(0, 1), zlim=(0, 1), title="ex7: the bird's pixels in RGB space, coloured by cluster")
    ax.legend(loc="upper left", fontsize=7)
    return rotate_gif(fig, ax, out / "rot360_ex7_rgb_clusters.gif", frames=6 if q else 48)


def pca_axes():
    X = load_mat("ex7data1.mat")["X"]
    mu, sd = X.mean(0), X.std(0)
    Xn = (X - mu) / sd
    U, S, _ = np.linalg.svd(Xn.T @ Xn / len(Xn))
    return X, Xn, mu, sd, U, S


def fig_ex7_pca(out, q):
    X, Xn, mu, sd, U, S = pca_axes()
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.2))
    a.scatter(X[:, 0], X[:, 1], s=18, facecolors="none", edgecolors=BLUE)
    for k, c in enumerate((RED, GREEN)):
        v = U[:, k] * np.sqrt(S[k]) * sd * 1.5
        a.annotate("", xy=mu + v, xytext=mu, arrowprops=dict(arrowstyle="->", color=c, lw=2.5))
    a.set(title="ex7: data and principal directions", xlabel="x1", ylabel="x2"); a.set_aspect("equal", "datalim")
    z = Xn @ U[:, :1]; rec = z @ U[:, :1].T
    b.scatter(Xn[:, 0], Xn[:, 1], s=18, facecolors="none", edgecolors=BLUE, label="normalised data")
    b.scatter(rec[:, 0], rec[:, 1], s=14, c=RED, label="projected on the first component")
    for p, r in zip(Xn[::3], rec[::3]):
        b.plot([p[0], r[0]], [p[1], r[1]], c=GRID, lw=0.8)
    b.set(title=f"keeping 1 of 2 dimensions keeps {S[0] / S.sum() * 100:.0f} % of the variance"); b.legend(); b.set_aspect("equal", "datalim")
    return save(fig, out, "fig_ex7_pca.png")


# ----------------------------------------------------------------------------- ex8: anomaly detection
def gaussian_params(X):
    return X.mean(0), X.var(0)


def gaussian_pdf(X, mu, var):
    return np.prod(np.exp(-((X - mu) ** 2) / (2 * var)) / np.sqrt(2 * np.pi * var), axis=1)


def select_threshold(yval, pval):
    best_eps, best_f1 = 0.0, 0.0
    for eps in np.linspace(pval.min(), pval.max(), 1000):
        pred = pval < eps
        tp = np.sum(pred & (yval == 1)); fp = np.sum(pred & (yval == 0)); fn = np.sum(~pred & (yval == 1))
        if tp == 0:
            continue
        prec, rec = tp / (tp + fp), tp / (tp + fn)
        f1 = 2 * prec * rec / (prec + rec)
        if f1 > best_f1:
            best_eps, best_f1 = eps, f1
    return best_eps, best_f1


def ex8_model():
    d = load_mat("ex8data1.mat")
    X, Xv, yv = d["X"], d["Xval"], d["yval"].ravel()
    mu, var = gaussian_params(X)
    eps, f1 = select_threshold(yv, gaussian_pdf(Xv, mu, var))
    return X, Xv, yv, mu, var, eps, f1


def fig_ex8(out, q):
    X, Xv, yv, mu, var, eps, f1 = ex8_model()
    g1, g2 = np.meshgrid(np.linspace(0, 30, 200), np.linspace(0, 30, 200))
    z = gaussian_pdf(np.column_stack([g1.ravel(), g2.ravel()]), mu, var).reshape(g1.shape)
    out_mask = gaussian_pdf(X, mu, var) < eps
    fig, ax = plt.subplots(figsize=(6.2, 5))
    ax.contour(g1, g2, z, levels=10.0 ** np.arange(-20, 0, 3), cmap="viridis")
    ax.scatter(X[~out_mask, 0], X[~out_mask, 1], s=14, c=BLUE, label="normal servers")
    ax.scatter(X[out_mask, 0], X[out_mask, 1], s=60, facecolors="none", edgecolors=RED, linewidths=1.8, label=f"flagged ({out_mask.sum()})")
    ax.set(xlabel="throughput (mb/s)", ylabel="latency (ms)", title=f"ex8: Gaussian anomaly detection, threshold {eps:.2e}, F1 {f1:.3f}"); ax.legend()
    return save(fig, out, "fig_ex8_anomaly.png")


def gif_ex8_gaussian(out, q):
    X, Xv, yv, mu, var, eps, f1 = ex8_model()
    g1, g2 = np.meshgrid(np.linspace(0, 30, 70), np.linspace(0, 30, 70))
    z = gaussian_pdf(np.column_stack([g1.ravel(), g2.ravel()]), mu, var).reshape(g1.shape)
    fig = plt.figure(figsize=(6.4, 5.2)); ax = fig.add_subplot(projection="3d"); dark3d(ax)
    ax.plot_surface(g1, g2, z, cmap="plasma", alpha=0.85, edgecolor="none")
    flagged = gaussian_pdf(X, mu, var) < eps
    ax.scatter(X[~flagged, 0], X[~flagged, 1], 0, c=BLUE, s=6, depthshade=False); ax.scatter(X[flagged, 0], X[flagged, 1], 0, c=RED, s=45, depthshade=False)
    ax.set(xlabel="throughput", ylabel="latency", zlabel="density", title="ex8: fitted 2-D Gaussian (red = flagged as anomalies)")
    return rotate_gif(fig, ax, out / "rot360_ex8_gaussian.gif", frames=6 if q else 48)


# ----------------------------------------------------------------------------- CoolProp Pro: lifetime cost (plain arithmetic)
def gif_lifecycle_surface(out, q):
    sys.path.insert(0, str(HERE))
    import coolprop_plots as plots
    fig = plots.plot_lifecycle_surface(60000, 40000, 15, prices=(0.05, 0.40), rates=(0.0, 0.12), maintenance_per_year=1500, n=20 if q else 30)
    fig.set_size_inches(6.4, 5.2)
    ax = fig.axes[0]
    ax.set_title("Lifetime cost over 15 years (illustrative inputs)")
    return rotate_gif(fig, ax, out / "rot360_lifecycle_surface.gif", frames=6 if q else 48)


def fig_lifecycle_cumulative(out, q):
    sys.path.insert(0, str(HERE))
    import coolprop_seasonal as ss
    years = np.arange(0, 21)
    options = {"standard plant: capital 40 000, 42 000 kWh a year": (40000, 42000, BLUE),
               "efficient plant: capital 55 000, 30 000 kWh a year": (55000, 30000, GREEN)}
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    curves = {}
    for label, (capex, kwh, col) in options.items():
        curves[label] = [capex if t == 0 else ss.lifecycle_cost(capex, kwh, 0.20, int(t), 0.05, 800)["total_pv"] for t in years]
        ax.plot(years, np.array(curves[label]) / 1e3, c=col, lw=2.2, label=label)
    a, b = (np.array(v) for v in curves.values())
    cross = np.where(b <= a)[0]
    if len(cross):
        t = cross[0]
        ax.axvline(t, c=GOLD, ls="--"); ax.text(t + 0.3, a.min() / 1e3 + 5, f"efficient plant is cheaper from year {t}", color=GOLD)
    ax.set(xlabel="years of operation", ylabel="cumulative cost, present value (thousands)",
           title="Lifetime cost over time (illustrative: 0.20 per kWh, 5 % discount, 800 a year upkeep)"); ax.legend(loc="upper left")
    return save(fig, out, "fig_lifecycle_cumulative.png")


# ----------------------------------------------------------------------------- the course's known answers
def known_answer_table():
    """Run checks.ipynb's code (about ten seconds) and return its rows: exercise, check, status, detail."""
    import contextlib
    import io
    import os
    nb = json.loads((HERE / "checks.ipynb").read_text(encoding="utf-8"))
    code = "".join(nb["cells"][1]["source"])
    ns = {"__name__": "__main__"}
    old = os.getcwd(); os.chdir(HERE)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, "checks.ipynb", "exec"), ns)
    finally:
        os.chdir(old)
    return [(r[0][0].replace(".ipynb", ""), r[0][2], r[1], r[2]) for r in ns["results"]]


def fig_known_answers(out, q):
    rows = known_answer_table()
    fig, ax = plt.subplots(figsize=(11, 0.46 * len(rows) + 1.4)); ax.axis("off"); ax.grid(False)
    cell_text = [[ex, chk[:62], re.sub(r", expected", "\nexpected", det), st] for ex, chk, st, det in rows]
    tbl = ax.table(cellText=cell_text, colLabels=["exercise", "check against the course's answer", "result of this run", "status"],
                   cellLoc="left", colLoc="left", loc="upper center", colWidths=[0.08, 0.5, 0.3, 0.09])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8); tbl.scale(1, 2.0)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor(GRID); cell.set_facecolor(PANEL if r else "#21262d"); cell.get_text().set_color(FG)
        if c == 3 and r:
            cell.get_text().set_color(GREEN if cell_text[r - 1][3] == "PASS" else RED); cell.get_text().set_weight("bold")
    npass = sum(r[2] == "PASS" for r in rows)
    ax.set_title(f"checks.ipynb: {npass} of {len(rows)} known answers reproduced by the notebooks", pad=12)
    return save(fig, out, "fig_known_answers.png")


# ----------------------------------------------------------------------------- driver
BUILDERS = [
    ("fig_ex1_regression.png", fig_ex1), ("rot360_ex1_cost_surface.gif", gif_ex1_surface),
    ("fig_ex2_logistic.png", fig_ex2_logistic), ("fig_ex2_regularised.png", fig_ex2_regularised),
    ("fig_ex3_digits.png", fig_ex3_digits), ("fig_ex3_confusion.png", fig_ex3_confusion), ("fig_ex4_hidden_units.png", fig_ex4_hidden),
    ("fig_ex5_curves.png", fig_ex5), ("fig_ex6_svm.png", fig_ex6),
    ("fig_ex7_bird.png", fig_ex7_bird), ("fig_ex7_pca.png", fig_ex7_pca), ("rot360_ex7_rgb_clusters.gif", gif_ex7_clusters),
    ("fig_ex8_anomaly.png", fig_ex8), ("rot360_ex8_gaussian.gif", gif_ex8_gaussian),
    ("rot360_lifecycle_surface.gif", gif_lifecycle_surface), ("fig_lifecycle_cumulative.png", fig_lifecycle_cumulative),
    ("fig_known_answers.png", fig_known_answers),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(HERE), help="folder to write into (default: this folder)")
    ap.add_argument("--only", nargs="*", default=[], help="only pictures whose name contains one of these words")
    ap.add_argument("--quick", action="store_true", help="few frames, small size, no notebook run (for tests)")
    a = ap.parse_args(argv)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    style(dpi=60 if a.quick else 110)
    made = []
    for name, fn in BUILDERS:
        if a.only and not any(w in name for w in a.only):
            continue
        if a.quick and name == "fig_known_answers.png":
            continue
        style(dpi=60 if a.quick else 110)               # some builders (coolprop_plots) change the global style
        made.append(fn(out, a.quick))
        print("wrote", made[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
