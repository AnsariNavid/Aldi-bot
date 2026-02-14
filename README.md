## ALDI TALK +1 GB Auto Booker (Playwright)

This script automates the ALDI TALK portal login and attempts to book a `+1 GB` data option.

### 1) Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
```

### 2) Run (headless Linux server)

```bash
python3 aldi_auto_booker.py \
  --username "015757343682" \
  --password "1374nn..AAansari" \
  --headless
```

Or via environment variables:

```bash
export ALDI_USERNAME="015757343682"
export ALDI_PASSWORD="1374nn..AAansari"
python3 aldi_auto_booker.py
```

### Notes
- The portal UI can change over time, so selectors are implemented with multiple fallbacks.
- The script stores screenshots in `./screenshots` for debugging.
- Exit code `0` = success detected, `1` = error/timeout, `2` = uncertain completion.
