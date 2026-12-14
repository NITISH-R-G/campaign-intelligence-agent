# Quickstart

Install 64-bit CPython 3.14.3. The commands below use PowerShell at the checkout root.

```powershell
py -3.14 -m venv .venv
$python = (Resolve-Path .venv/Scripts/python.exe).Path
& $python -m pip install -r code/requirements-scored.txt
& $python -m pip check
& $python code/main.py --help
& $python code/evaluation/main.py --help
```

After [dataset setup](dataset-setup.md), run the key-free scripted path.

```powershell
& $python code/main.py --mock scripted --run-id local-samples --requests dataset/sample_marketing_requests.csv --out code/runs/local-samples/output.csv
& $python code/evaluation/main.py --run-id local-samples --semantic off
```

Read the CSV and evaluation report in `code/runs/local-samples/`. For portable tests, audio dependencies and live reproduction, see [advanced reproduction](reproducibility.md).
