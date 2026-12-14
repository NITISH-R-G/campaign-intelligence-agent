# Advanced reproducibility

The submitted plans come from `scored-final-20261213`. The solver, evaluator, prompts and configuration match `freeze-20261213T093307Z`. The agent chooses its own investigations through the OpenAI Responses API. The local code retrieves evidence, computes metrics and checks proposals. The evaluator has a separate SQL implementation.

## Reproduce from a clean directory

Open the repository root and provide the authorized official dataset alongside the code. Use a new directory so a reproduction cannot overwrite the submitted reports. The tested environment was 64-bit Windows with CPython 3.14.3. The short requirements file pins the direct runtime packages. The complete environment used for the build, including pytest, is pinned in `requirements-scored.txt`.

```powershell
py -3.14 -m venv .venv
$python = (Resolve-Path .venv\Scripts\python.exe).Path
$env:PYTHONUTF8 = '1'
& $python -m pip install -r code/requirements-scored.txt
& $python -m pip check
```

Use an environment secret named `OPENAI_API_KEY` for live runs. The optional `code/.env.example` shows the variable name. Never commit a filled file. Set up local models before generation. The following commands provision the cached small multilingual model and the sound classifier. They require network access for public weights. They make no Responses API calls.

```powershell
& $python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', revision='536b0662742c02347bc0e980a01041f333bce120', allow_patterns=['model.bin','config.json','tokenizer.json','vocabulary.txt'])"
New-Item -ItemType Directory -Force code/runs/capability-models | Out-Null
$yam = 'code/runs/capability-models/yamnet.tflite'
Invoke-WebRequest 'https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite' -OutFile $yam
if ((Get-FileHash $yam -Algorithm SHA256).Hash -ne '4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf') { throw 'YAMNet checksum mismatch' }
```

Use a Tesseract 5 installation with English data. Put the binary on PATH or set `CAMPAIGN_TESSERACT` to its path. Check the installed languages with `tesseract --list-langs`. The submitted run used the default English OCR pack. For separate multilingual experiments install matching `tessdata_fast` language files, set `TESSDATA_PREFIX` to their folder and set `CAMPAIGN_OCR_LANGUAGES` to `eng+spa+tel+mar+hin`. Lingua identifies body and button languages separately from audience settings. FFmpeg comes with imageio-ffmpeg. Faster Whisper runs locally. For external weights set `CAMPAIGN_WHISPER_MODEL` to the local model directory and `CAMPAIGN_WHISPER_REVISION` to its checksum or revision. `CAMPAIGN_AUDIO_EVENT_MODEL` overrides the sound classifier path. Missing model evidence is recorded as unavailable. That condition does not prove silence.

## Generation and evaluation

Live calls incur charges. Use an authorized account with access to the models. The scored policy contains a $45 envelope, a $100 global guard and per-call reservations. These are ceilings in the software. A fresh ledger starts locked. Only the owner of the budget should enable the scored envelope for a separate reproduction. From the same parent directory, on that fresh installation only, run the following initialization after approval.

```powershell
& $python -c "import sys; sys.path.insert(0,'code'); from pathlib import Path; from costguard import open_ledger; open_ledger(budget=Path('code/config/budget_scored.toml')).authorize('stage2_scored','Owner authorized this separate reproduction')"
```

The generation command uses the release request file and writes the generated CSV beside `code/`.

```powershell
& $python code/main.py --envelope stage2_scored --budget-policy code/config/budget_scored.toml --workers 8 --require-complete --run-id reproduction --out output.csv
```

After successful generation run the evaluator once.

```powershell
& $python code/evaluation/main.py --run-id reproduction --budget-policy code/config/budget_scored.toml --require-complete --semantic live --workers 10
```

Generation checkpoints, model turns and tool evidence live in `code/runs/reproduction/`. Reuse the same ID and arguments to resume interrupted generation. Strict mode stops publication on an incomplete case. To resume missing semantic verdicts from a blocked first attempt use the evaluation command with `--resume-semantic 1`. A cold run can incur extra asset calls. The submitted run reused factual observations from earlier runs. The original scored records are retained privately. Models are nondeterministic, including image descriptions, follow-up questions and repairs. The commands reproduce the process and can yield different plans and costs.

## Offline checks

The scripted policy exercises the harness only. These commands use no paid key. The synthetic fixtures are built locally from the supplied schema and media. A checkout-only test of Git ignore rules and the external packaging utility is outside this ZIP. Run that test in the development checkout.

```powershell
& $python code/evaluation/synthetic/build.py
& $python code/evaluation/heldout/build.py
& $python -m pytest -q code/tests -k 'not test_key_never_leaves_memory'
& $python code/main.py --mock scripted --run-id offline37 --requests dataset/sample_marketing_requests.csv --out code/runs/offline37/output.csv
& $python code/evaluation/main.py --run-id offline37 --semantic off
```
