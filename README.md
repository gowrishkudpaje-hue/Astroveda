# AstroVeda AI backend

FastAPI server that calculates Vedic astrology charts with the Swiss Ephemeris.

- Run locally: `pip install -r requirements.txt`, then `uvicorn app.main:app --port 8000` (Python 3.11)
- Hosting: `render.yaml` and `Dockerfile` set it up on Render
- Settings: see `.env.example`

Licensed under the GNU Affero General Public License v3 (see `LICENSE`).
Uses the Swiss Ephemeris, copyright Astrodienst AG, under the AGPL.
