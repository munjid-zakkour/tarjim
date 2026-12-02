# Translating Tarjim

Tarjim ships seven languages: English (source), العربية, 简体中文, Español, Français, Türkçe, Deutsch. English and Arabic are complete; the other five are drafts marked `needs-review`.

## What to translate

- **UI strings:** `tarjim/i18n/locales/<locale>.json`. One catalog per locale, shared by the CLI, TUI and Web UI.
- **READMEs:** `README.<locale>.md`.

## Catalog format

Each value is either a plain string or, for counts, a map of CLDR plural categories:

```json
"msg.jobs": { "one": "{count} download", "other": "{count} downloads" }
```

`{count}` and other `{name}` placeholders must be preserved exactly. The required plural categories depend on the language:

| Language | Categories |
|---|---|
| Arabic | zero · one · two · few · many · other |
| English, Spanish, German | one · other |
| French | one (0 and 1) · other |
| Chinese, Turkish | other |

A parity test (`tests/test_i18n_parity.py`) enforces that every locale has the same keys as English and all required plural categories — so a missing key fails CI.

## Workflow

1. Edit the JSON (or the README) directly, **or** use Crowdin (`crowdin.yml` is included; set `CROWDIN_PROJECT_ID` and `CROWDIN_PERSONAL_TOKEN`).
2. Keep `"_meta": { "status": "needs-review" }` until a native speaker has reviewed the file, then change it to `"reviewed"`.
3. Arabic is reviewed with the maintainer; the other languages are open for community review.

## Testing your translation

```bash
pytest tests/test_i18n.py tests/test_i18n_parity.py
```
