# Publishing Tarjim — exact steps

> These are the **outward, irreversible** actions. Run them yourself, or authorize them one by one. Nothing here has been done. Current state: branch `rebuild/v2`, **no git remote**, `gh` not installed, version `2.0.0-dev`.

## 0. Prerequisites (your machine, your accounts)

```bash
brew install gh && gh auth login
```

Create (or confirm) the accounts/names you want — all free as of 2026-12-02: GitHub org `tarjimhq`, PyPI `tarjim`, domain `tarjim.io`/`.sh`. **From Syria, verify each service is reachable from your account first.**

## 1. Finalize the version

Set the release version in `tarjim/__init__.py` (`__version__ = "2.0.0"`) and move the `[Unreleased]` section of `CHANGELOG.md` to `## [2.0.0] — <date>`. Commit.

## 2. Make `rebuild/v2` the main line

`main` is the original baseline and is an ancestor of `rebuild/v2`, so this fast-forwards cleanly:

```bash
git checkout main && git merge --ff-only rebuild/v2 && git checkout rebuild/v2
```

## 3. Create the GitHub repo and push

Either via the CLI:

```bash
gh repo create tarjimhq/tarjim --public --source=. --remote=origin --push
```

…or create the empty repo on github.com, then:

```bash
git remote add origin https://github.com/tarjimhq/tarjim.git && git push -u origin main
```

CI (`.github/workflows/ci.yml`) runs on this push.

## 4. Signing key (for signed checksums)

```bash
minisign -G -p tarjim-minisign.pub -s tarjim-minisign.key
```

Commit `tarjim-minisign.pub` to the repo; add the **private** key as the repo secret `MINISIGN_SECRET_KEY` (Settings → Secrets → Actions). Never commit the private key.

## 5. Tag the release → artifacts build automatically

```bash
git tag v2.0.0 && git push origin v2.0.0
```

`release.yml` then builds the wheel+sdist, generates `sbom.cdx.json` + `SHA256SUMS`, signs them (if the key secret is set), attaches a build-provenance attestation, and creates the GitHub Release.

## 6. Optional registries (each a separate, deliberate step)

- **PyPI** (recommended: Trusted Publishing, no token): configure an OIDC publisher for `tarjim` on PyPI, then add a `pypa/gh-action-pypi-publish` step — or, once, manually:
  ```bash
  .venv/bin/python -m pip install twine && .venv/bin/twine upload dist/*
  ```
- **Docker:** `docker build -t tarjimhq/tarjim:2.0.0 . && docker push tarjimhq/tarjim:2.0.0`
- **Homebrew / winget / Flathub:** submit manifests referencing the GitHub Release assets + their SHA256SUMS.

## Locally built artifacts (ready to attach)

`dist/` currently holds the built `*.whl`, `*.tar.gz` and `SHA256SUMS` (regenerate any time with `python -m build`). They are git-ignored on purpose — they are release uploads, not source.

## What I will not do without your explicit, per-step go-ahead
Create accounts or register package names (you do these), push to a public remote, create releases, or upload to any registry.
