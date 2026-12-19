"""make_figures.py: the numbers behind the pictures match the course's published answers, and the build works.

Needs numpy, scipy, matplotlib, Pillow and scikit-learn (requirements-ml.txt), so it runs in the coursera-ml workflow.
"""
import numpy as np
import pytest
from PIL import Image

import make_figures as mf


def test_ex1_gradient_descent_matches_the_course():
    theta, hist, _, path = mf.ex1_fit()
    assert theta.tolist() == pytest.approx([-3.6303, 1.1664], abs=1e-3)          # ex1.pdf: theta after 1500 iterations
    assert hist[-1] < hist[0] and len(path) == 1501


def test_ex2_logistic_regression_matches_the_course():
    theta, cost, _ = mf.ex2_admission()
    assert theta.tolist() == pytest.approx([-25.161, 0.206, 0.201], abs=2e-3)     # ex2.pdf
    assert cost == pytest.approx(0.203, abs=1e-3)


def test_ex3_supplied_network_accuracy_is_97_5_percent():
    pred, y = mf.network_predictions()
    assert np.mean(pred == y) * 100 == pytest.approx(97.5, abs=0.1)      # ex3.pdf: "about 97.5 %"


def test_ex7_first_principal_component_and_kmeans():
    _, _, _, _, U, S = mf.pca_axes()
    assert abs(U[0, 0]) == pytest.approx(0.7071, abs=1e-3)               # ex7.pdf: about [-0.707 -0.707]
    A, P, cent, idx = mf.bird_clusters()
    assert cent.shape == (16, 3) and len(idx) == len(P)
    one_colour = np.sum((P - P.mean(0)) ** 2)
    assert np.sum((P - cent[idx]) ** 2) < 0.2 * one_colour               # 16 colours explain most of the variation


def test_ex8_threshold_and_f1_match_the_course():
    X, Xv, yv, mu, var, eps, f1 = mf.ex8_model()
    assert eps == pytest.approx(8.99e-05, abs=2e-7)                      # ex8.pdf: epsilon = 8.99e-05, F1 = 0.875
    assert f1 == pytest.approx(0.875, abs=1e-3)


def test_quick_build_writes_every_picture(tmp_path):
    assert mf.main(["--quick", "--out", str(tmp_path)]) == 0
    expected = [n for n in mf.OUTPUTS if n != "fig_known_answers.png"]    # that one runs checks.ipynb, so --quick skips it
    for name in expected:
        assert (tmp_path / name).stat().st_size > 1000, name
        with Image.open(tmp_path / name) as im:
            im.verify()
    for gif in (n for n in expected if n.endswith(".gif")):
        with Image.open(tmp_path / gif) as im:
            assert im.n_frames > 1 and im.info.get("loop") == 0, gif     # a looping animation
    assert set(mf.OUTPUTS) == {n for n, _ in mf.BUILDERS}
