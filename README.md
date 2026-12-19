# thermo-ml-lab

A Python lab with two parts that live side by side in one flat folder (no sub-folders):

* **CoolProp Pro** (v0.56.0): an add-on for [CoolProp](http://www.coolprop.org/) that models refrigeration, heat-pump and power cycles, then adds seasonal performance, lifetime cost, carbon emissions, a Streamlit app and Excel/PDF export.
* **Machine learning course exercises**: Python 3 Jupyter notebooks for exercises ex1 to ex8 of Andrew Ng's Machine Learning course, with a Jupyter-free checker and a notebook (`checks.ipynb`) that tests the results against the course's known answers.

The pictures below are generated from this repository's own data by `make_figures.py`.

## 360° rotating diagrams

Each GIF turns a full 360° and loops. They were made from the exercise data (ex1, ex7, ex8) and from the lifetime-cost arithmetic.

<table>
<tr>
<td align="center"><img src="rot360_ex1_cost_surface.gif" width="400" alt="Rotating 3D surface of the ex1 cost function with the gradient descent path"><br><sub><b>ex1</b>: cost J(θ0, θ1) of linear regression, with the gradient-descent path</sub></td>
<td align="center"><img src="rot360_ex7_rgb_clusters.gif" width="400" alt="Rotating 3D scatter of the bird picture's pixels in RGB space coloured by k-means cluster"><br><sub><b>ex7</b>: the bird picture's pixels in RGB space, grouped into 16 colours by k-means</sub></td>
</tr>
<tr>
<td align="center"><img src="rot360_ex8_gaussian.gif" width="400" alt="Rotating 3D surface of the fitted two-dimensional Gaussian with anomalies marked"><br><sub><b>ex8</b>: fitted 2-D Gaussian; red points fall below the threshold and are flagged</sub></td>
<td align="center"><img src="rot360_lifecycle_surface.gif" width="400" alt="Rotating 3D surface of lifetime cost against electricity price and discount rate"><br><sub><b>CoolProp Pro</b>: lifetime cost against electricity price and discount rate (illustrative inputs)</sub></td>
</tr>
</table>

## Graphs and charts

### Course exercises

![ex1: linear regression and gradient descent](fig_ex1_regression.png)

![ex2: logistic regression boundary and probability](fig_ex2_logistic.png)

![ex2: regularisation with lambda 0, 1 and 100](fig_ex2_regularised.png)

![ex5: learning curves and validation curve](fig_ex5_curves.png)

![ex6: support vector machines](fig_ex6_svm.png)

![ex7: image compression with k-means](fig_ex7_bird.png)

![ex7: principal component analysis](fig_ex7_pca.png)

![ex8: Gaussian anomaly detection](fig_ex8_anomaly.png)

| ex3: sample digits | ex3: confusion matrix of the supplied network | ex4: hidden units |
|---|---|---|
| ![100 random handwritten digits](fig_ex3_digits.png) | ![Confusion matrix](fig_ex3_confusion.png) | ![25 hidden units drawn as images](fig_ex4_hidden_units.png) |

### Do the notebooks reproduce the course's answers?

`checks.ipynb` runs the exercise notebooks and compares specific values with the answers printed in the course handouts. This table is the result of one run of it:

![Known answers table from checks.ipynb](fig_known_answers.png)

### CoolProp Pro

![Architecture of CoolProp Pro](architecture.png)

![Cumulative lifetime cost of two plants](fig_lifecycle_cumulative.png)

The two charts below are the lifetime-cost surface and tornado chart from [COOLPROP_PRO.md](COOLPROP_PRO.md). All lifetime-cost inputs in these pictures are made up to show the shape of the results; they describe no real plant.

![Lifetime cost surface](lifecycle_surface.png)

![Tornado chart of lifetime cost](lifecycle_tornado.png)

## What is in the folder

| Files | What they are |
|---|---|
| `coolprop_pro.py`, `coolprop_seasonal.py`, `coolprop_compare.py`, `coolprop_plots.py`, `coolprop_export.py`, `coolprop_app.py`, `verify_with_coolprop.py` | CoolProp Pro modules. Start with [COOLPROP_PRO.md](COOLPROP_PRO.md) (features, commands, version history) and [CHANGELOG.md](CHANGELOG.md) |
| `pyproject.toml` | Installs CoolProp Pro as a package: `pip install .` adds the `coolprop-pro`, `coolprop-seasonal`, `coolprop-lifecycle`, `coolprop-export` and `coolprop-verify` commands |
| `CoolProp_Pro_Showcase.ipynb` | Notebook that uses all of CoolProp Pro (outputs are empty until you run it; needs CoolProp) |
| `ex1.ipynb` … `ex8.ipynb`, `ex6_spam.ipynb`, `index.ipynb`, `checks.ipynb` | The course notebooks. See [COURSERA_ML.md](COURSERA_ML.md) for the table of exercises and notes on the Python 3 port |
| `*.mat`, `*.txt`, `bird_small.png` | The course data (inputs of the notebooks) |
| `check_notebooks.py` | Checks and runs the notebooks without Jupyter |
| `make_figures.py` | Draws every picture on this page |
| `test_*.py`, `fake_coolprop.py` | Tests (`fake_coolprop.py` is a toy fluid so most tests run without CoolProp) |
| `requirements.txt`, `requirements-dev.txt` | Dependencies of CoolProp Pro |
| `requirements-ml.txt`, `requirements-ml-dev.txt` | Dependencies of the notebooks and `make_figures.py` |
| `Dockerfile`, `Dockerfile.jupyter`, `docker-compose.yml`, `DOCKER.md` | Docker: Streamlit app and JupyterLab ([DOCKER.md](DOCKER.md)) |
| `.github/` | GitHub Actions workflows and Dependabot. This is the one folder the repository needs, because GitHub only reads workflows from `.github/workflows/` |

Names show which part a file belongs to: `coolprop_*` and `verify_with_coolprop.py` are CoolProp Pro, `ex*` and `checks.ipynb` are the course, `fig_*` and `rot360_*` are generated pictures.

## Setup

Use a separate virtual environment for each part, since their dependencies differ.

```bash
# CoolProp Pro
python -m venv .venv-coolprop && . .venv-coolprop/bin/activate
pip install -r requirements.txt            # or: pip install ".[app]" for the package and the Streamlit app
streamlit run coolprop_app.py              # the app (needs streamlit)

# Course notebooks and pictures
python -m venv .venv-ml && . .venv-ml/bin/activate     # Windows: .venv-ml\Scripts\activate
pip install -r requirements-ml.txt
jupyter lab                                # open index.ipynb
python make_figures.py                     # redraw every picture (about half a minute)
```

On Windows PowerShell, activate with `.\.venv-coolprop\Scripts\Activate.ps1` instead.

## Tests and continuous integration

```bash
pip install -r requirements-dev.txt && pytest -q --ignore=test_notebooks.py --ignore=test_make_figures.py   # CoolProp Pro
pip install -r requirements-ml-dev.txt && pytest -q test_notebooks.py test_make_figures.py                   # notebooks and pictures
python check_notebooks.py --run            # execute every notebook headless (about two minutes)
```

Two workflows in `.github/workflows/` run these: `coolprop-pro.yml` (Python 3.12 and 3.13, with real CoolProp installed) and `coursera-ml.yml` (static checks, then every notebook is executed).

`test_make_figures.py` checks the routines behind the pictures against the course's published answers: ex1 θ = [−3.6303, 1.1664], ex2 θ = [−25.161, 0.206, 0.201] with cost 0.203, 97.5 % accuracy of the ex3 network, ex7's first principal component, and ex8's threshold 8.99e-05 with F1 0.875.

## Honest status

* **Not run against real CoolProp in this build.** CoolProp could not be installed where this was prepared, so the cycle maths, seasonal performance, lifetime cost and export were tested against a toy fluid, and `test_with_real_coolprop.py` was skipped. The first run of the `coolprop-pro` workflow (or `pytest` on your machine) is the real check. For the same reason the pictures on this page do not include thermodynamic diagrams (T-s, p-h); `coolprop_plots.save_all(...)` draws them on a machine that has CoolProp.
* The ex1 to ex8 pictures are drawn by the small routines in `make_figures.py`, not copied from the notebooks' outputs. They use the same data and the same method, and the routines are checked against the course answers listed above.
* The Streamlit widgets could not be run where this was prepared (Streamlit was not installed); the functions behind them are tested.
* The Docker images and the workflows have not been run yet.
* `ex6_spam.ipynb` needs `nltk` (in `requirements-ml.txt`).
* `ex4.ipynb` reads `ex3data1.mat` and `ex3weights.mat`, because the ex3 and ex4 data files are byte-identical.

## Course material and licence

The data files and the exercises come from the Coursera / Stanford Machine Learning course (the assignment PDFs are not included). Check the course's terms before publishing them in a public repository. CoolProp is MIT-licensed; this repository does not yet contain a `LICENSE` file for its own code, so choose one before you publish.

The CoolProp Pro add-on was written with AI assistance (Claude); see [COOLPROP_PRO.md](COOLPROP_PRO.md).
