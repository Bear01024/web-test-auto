# SauceDemo Python Playwright test

The project separates Page Objects (`pages/`) from test cases (`tests/`).

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The test uses an installed Google Chrome channel, so a separate Chromium download is not required.

## Run

Headless validation:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Visible browser:

```powershell
.\.venv\Scripts\python.exe -m pytest --headed
```

Optional credentials can be supplied with `SAUCE_USERNAME` and `SAUCE_PASSWORD` environment variables.
