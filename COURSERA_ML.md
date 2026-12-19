# Coursera Machine Learning (Python 3)

Python 3 Jupyter notebooks for the programming exercises of Andrew Ng's Machine Learning course,
ported from the original Python 2 / Octave-era notebooks.

| Exercise | Notebook | Topic |
|---|---|---|
| ex1 | `ex1.ipynb` | Linear regression, gradient descent, normal equations; extra sections 3.3 (learning-rate comparison) and 3.4 (cross-check with scikit-learn) |
| ex2 | `ex2.ipynb` | Logistic regression, regularisation, decision boundaries; extra sections 2.5 (choosing lambda on a hold-out set) and 2.6 (cross-check with scikit-learn) |
| ex3 | `ex3.ipynb` | One-vs-all classification of handwritten digits; extra section 2.3 (vectorised forward pass, confusion matrix, accuracy per digit) |
| ex4 | `ex4.ipynb` | Feedforward neural network, backpropagation, gradient checking |
| ex5 | `ex5.ipynb` | Regularised linear regression, bias/variance, learning curves; extra sections 3.4 (lambda search with the training set's scaling, then the test set error) and 3.5 (degree 6 against the course's degree 8) |
| ex6 | `ex6.ipynb` | Support vector machines (linear and Gaussian kernels) |
| ex6 | `ex6_spam.ipynb` | Spam classification from email text (needs `nltk`) |
| ex7 | `ex7.ipynb` | K-means clustering, PCA, image compression |
| ex8 | `ex8.ipynb` | Anomaly detection and collaborative filtering |

The repository has no sub-folders: the notebooks and their data files (`.mat`, `.txt`, `bird_small.png`) sit together in the top folder, and the notebooks read their data from the folder they are in, so run them from there (Jupyter does this by default). `ex4.ipynb` reuses `ex3data1.mat` and `ex3weights.mat`, because the ex3 and ex4 files are byte-identical. The assignment PDFs are not included; get them from the course.

## Start here

* `index.ipynb`: links to every exercise notebook.
* `checks.ipynb`: runs the exercises and reports PASS or FAIL against the course's known answers.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-ml.txt
jupyter notebook                   # or: jupyter lab
```

Tested with Python 3.12, NumPy 2.5, SciPy 1.18, Matplotlib 3.11, pandas 3.0 and scikit-learn 1.9.
The Docker image and the CI workflow use Python 3.13, which has not been tested yet.

## Notes on the port

* **Python 3 syntax:** `print` statements became `print()` calls and `xrange` became `range`.
* **Removed library functions:** `scipy.misc.toimage` and `scipy.misc.imread` were replaced with
  Pillow (`toimage()` is defined in each notebook that used it). `fig.gca(projection='3d')` became
  `fig.add_subplot(projection='3d')`.
* **Array shapes:** NumPy no longer converts 1-element arrays to scalars implicitly, so the
  notebooks use small helpers (`_scalar`, `_int`) for those conversions. The helpers raise an error
  if given anything other than a single value, so shape bugs are not hidden.
* **Optimisers:** `scipy.optimize.minimize` now receives a 1-D starting vector (ex2).
* **Kernel:** all notebooks now use the `python3` kernel.
* **Bug fix in ex4:** the regularised cost penalised the bias weights (the first column of each
  Theta matrix). The course excludes them, and the gradient code already did. The cost now gives
  0.383770 for lambda = 1, matching the course; the old value was 0.384488. Regularised training in
  later ex4 cells therefore gives slightly different weights from the original notebook.
* **ex8 movie file** is read as Latin-1 because the source file is not UTF-8.

Results agree with the original Python 2 outputs wherever the computation is deterministic: costs,
gradients, F1 scores and the gradient checks match to several decimal places. Some values differ
because iterative optimisers (`fmin_cg`, `minimize`) now stop at slightly different points with
newer SciPy, so accuracy figures and recommendation lists can differ slightly from the stored
outputs in the original course notebooks. The notebooks that use random numbers (ex3, ex4, ex5, ex7, ex8) now seed them in their first code cell, so reruns pick the same entries and initial values. The stored outputs of those cells come from earlier unseeded runs, so they can differ from what you see now; remove the seed lines for fresh draws.

Outputs stored in the notebooks come from a run with the versions listed above. The extra sections 3.3 and 3.4 of `ex1.ipynb` were added later and are saved without outputs (they run in a second; on the housing data the normal equation, scikit-learn and 400 steps of gradient descent at alpha = 0.1 all give $293081.46 for the 1650 sq ft, 3 bedroom house, and alpha = 1.3 diverges).
The extra sections 2.5 and 2.6 of `ex2.ipynb` are also saved without outputs: on the fixed seed-0 split the hold-out accuracy peaks at lambda = 0.1, and at lambda = 1 the cost from this notebook's optimiser and from scikit-learn (`C = 1 / lambda`) both come to 0.529003.
The extra section 2.3 of `ex3.ipynb` is saved without outputs too (it needs only the provided weights and runs in a second): the vectorised forward pass gives the same 97.5 % as the loop, digit 9 is the weakest (95.8 %) and the commonest mistake is a 3 read as a 5 (8 times).
The extra section 3.4 of `ex5.ipynb` is saved without outputs too. Run here, it picked lambda = 0.3 on the cross validation set and gave a test error of 5.78 (degree-5 polynomial, so not comparable with the course's degree-8 figure of about 3.86).
Section 3.5 of `ex5.ipynb` (also without outputs) gave a test error of 3.76 for the course's degree-8 polynomial at lambda = 3, close to the course's figure of about 3.86 (the optimiser stops at slightly different points); the degree-6 fit gave 2.86 at the same lambda. Section 3.4 picked lambda = 0.3 from the 21 cross validation points, which gave a worse test error than lambda = 1 or 3, so a choice made on so few points is noisy.
`checks.ipynb` covers 10 known answers across ex1 to ex8. ex7 has no single known answer to check.
`ex6_spam.ipynb` is saved without outputs; run it after installing `nltk`.

## Checking the notebooks without Jupyter

```bash
python check_notebooks.py          # static checks: kernel, Python 2 leftovers, missing data files, cell ids,
                                   # a traceback saved in a notebook's output,
                                   # and (with no pattern) CI matrix / README table / index links in step
python check_notebooks.py --run    # also execute every notebook headless (about two minutes)
python check_notebooks.py ex5 --run
python check_notebooks.py --run --timings   # seconds per notebook
python check_notebooks.py --json            # the report as JSON, for scripts
pip install -r requirements-ml-dev.txt && pytest -q test_notebooks.py
```

`--run` stops at the first failing cell of a notebook and names it. `ex6_spam.ipynb` reports a missing
module until `nltk` is installed. It is a smoke test: `checks.ipynb` (which `--run` includes) is what
compares numbers with the course's known answers.

## Continuous integration

`.github/workflows/coursera-ml.yml` (at the repository root, where GitHub looks for workflows) first runs the fast static checks and tests, then executes every notebook on each push and pull request, so a
broken notebook is caught early.

## Course material

The data files (`*.mat`, `*.txt`, `bird_small.png`) come from the Coursera / Stanford ML course, and the notebooks follow its exercises. The assignment PDFs were removed from this copy. Check the course's terms before publishing the data files in a public repository.

## Run with Docker (no local installs)

```bash
docker build -f Dockerfile.jupyter -t coursera-ml .
docker run --rm -p 8888:8888 coursera-ml
```

See `DOCKER.md` for details, including how to keep edits on your disk.
