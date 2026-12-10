# Run the extraction prototype

Run these commands from the repository root. Python 3.11+ and GNU Make are required.

```sh
make setup
make run
make test
```

No environment activation is needed: Make uses `.venv/bin/python` directly.
`make run` prints the supplied form evidence followed by repair-document evidence.
It does not start an API, UI, or full claim-decision pipeline; those are not yet
implemented in this branch.

## Use an existing environment

The environment already used for development is available through:

```sh
make run VENV=/tmp/vericlaim-venv
make test VENV=/tmp/vericlaim-venv
```

Your local `veriClaimv` can also be used:

```sh
make setup VENV=veriClaimv
make run VENV=veriClaimv
```

Pass the same VENV override to subsequent commands. Setup installs dependencies
but never deletes or recreates an existing working environment.

## Individual parsers

```sh
make form
make document
make form FORM="path/to/claim.json"
make document DOCUMENT="path/to/repair quote.pdf"
make test-document
```

Form input must be a single claim JSON object, not the synthetic dataset's array.
The form command validates/extracts form fields; it does not inspect attachment
files. TXT/PDF parsing prints both evidence and issues. An extraction issue results
in a nonzero exit status, even when useful partial evidence is returned.

## Real pretrained vision

```sh
make setup-vision
make download-model
make vision IMAGE="path/to/car.jpg"
```

Vision setup installs CPU PyTorch and Transformers. Model download is a separate,
explicit step (~600 MB). Weights go to `/tmp/vericlaim-models`; change the directory
with `MODEL_CACHE=/your/cache` on both download and vision commands. Temporary
directories may be cleared by the operating system.

The current development environment already has the dependencies and weights:

```sh
make vision VENV=/tmp/vericlaim-venv IMAGE="path/to/car.jpg"
```

Vision accepts JPEG/PNG, not the supplied SVG diagrams. It produces experimental
CLIP hypotheses requiring human review. Abstention or another extraction issue
causes a nonzero exit status; inspect the JSON rather than interpreting that alone
as a program crash. See [vision details](backend/vision/README.md).

## Tests and help

```sh
make test
make test-document
make test-vision
make help
```

Unit tests use fake model scores and need no weights or network access.
`make setup` includes Pillow for these tests; only real inference requires
`make setup-vision`. Missing files or an invalid JSON document can also cause
commands to exit with an error.
