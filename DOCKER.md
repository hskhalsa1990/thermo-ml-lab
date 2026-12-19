# Running in Docker

You only need Docker installed. Neither image has been built in the environment where this was written, so
run it once and report problems.

## Both at once

```bash
docker compose up
```

* Streamlit app (CoolProp Pro): http://localhost:8501
* JupyterLab (course notebooks): http://localhost:8888 (the login token is printed in the container log)

## One at a time

```bash
docker build -t coolprop-pro .                              # uses Dockerfile
docker run --rm -p 8501:8501 coolprop-pro

docker build -f Dockerfile.jupyter -t coursera-ml .
docker run --rm -p 8888:8888 coursera-ml
```

To keep your notebook edits on your own disk, mount the folder:
`docker run --rm -p 8888:8888 -v "$(pwd)":/app coursera-ml` (PowerShell: `${PWD}` instead of `$(pwd)`).

## Notes

* `ex6_spam.ipynb` uses `nltk`, which is in `requirements-ml.txt` and so in the Jupyter image.
* Both images use Python 3.13 (`python:3.13-slim`). The notebooks were tested on Python 3.12; the 3.13 images have not been built or run yet.
* `.dockerignore` leaves out the `.gif` files (they are only for the README).
