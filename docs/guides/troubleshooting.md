# Troubleshooting

| Symptom | Check |
|---|---|
| Missing requests, database or media | Use the [official layout](dataset-setup.md) and run from the root. |
| Dependency error | Use CPython 3.14.3, install the locked manifest and run `pip check`. |
| OCR unavailable | Verify Tesseract and its language data. Set `CAMPAIGN_TESSERACT` or use PATH. |
| Audio unavailable | Check the Whisper model, CPU dependencies and YAMNet model path separately. |
| Budget refusal | Check model access, envelope approval and the intended ledger. |
| Interrupted generation | Resume with the same run ID and options. Inspect unresolved checkpoints. |
| Checkout-only test fails | The portable suite excludes one test that requires the competition checkout’s packaging tool. |
| New results differ | Model outputs, availability, costs and cache state may vary between runs. |
