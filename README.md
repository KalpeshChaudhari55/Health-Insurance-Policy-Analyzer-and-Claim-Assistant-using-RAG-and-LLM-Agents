# Health Insurance Policy Analyzer and Claim Assistant

A client-ready health insurance policy analyzer. Clients upload their own PDF, TXT, or Markdown policy in the browser, then ask questions against its clauses. The project ships without policy documents. Offline mode uses deterministic checks and local hashing embeddings; an LLM is optional.

```text
Browser / CLI -> Flask / ClaimAssistant -> deterministic checks + hybrid FAISS search
                                         -> clause chunker -> policy PDF/TXT/MD
```

## Design decisions

- Each numbered clause is a retrieval unit; long text is split into parts retaining the clause id.
- FAISS retrieval combines vector distance with keyword overlap and supports section/source filters.
- Exclusion, waiting period, and claim checklist checks run as deterministic tools. Date eligibility is computed in Python.
- Citations are resolved against indexed clause ids before returning. LLM failures fall back to offline mode.
- LLM mode activates only when `LLM_PROVIDER` is set. Hashing embeddings need no network or API key.

| Verdict | Meaning |
|---|---|
| COVERED | Wording supports coverage without a detected special limit |
| COVERED_WITH_CONDITIONS | Benefit, exception, or policy conditions apply |
| NOT_COVERED | A relevant exclusion applies |
| NOT_YET_ELIGIBLE | A computed waiting period has not elapsed |
| NEEDS_REVIEW | No specific clause supports a conclusion |
| INFO | Claim process information |

## Quick start

Use Python 3.10 or newer.

On Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Open http://localhost:5000, upload a client's policy, and ask a question. Uploads are stored locally in `data/uploads/`, and the search index is stored locally in `data/faiss_index/`. Both directories are excluded from version control. The app runs without an API key and does not send policy contents to an LLM unless optional LLM mode is configured.

On macOS/Linux, use `python3 -m venv .venv`, `source .venv/bin/activate`, and `cp .env.example .env` for the corresponding setup commands.

To enable optional OpenAI mode, set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`; `LLM_MODEL` selects the model. The default uses local hashing embeddings.

## CLI and API

```sh
python cli.py ask "Is LASIK surgery covered?"
python cli.py ask "Is knee replacement covered?" --policy-start 2026-03-01 --treatment-date 2026-12-01 --json
python cli.py clauses
curl http://localhost:5000/health
curl -H "Content-Type: application/json" -d '{"question":"Is LASIK covered?"}' http://localhost:5000/api/ask
```

`POST /api/ask` accepts `question`, `policy_start`, `treatment_date`, `is_accident`, `is_pre_existing`, and `claim_type`. Upload PDF/TXT/MD at `POST /api/upload`; list policies at `GET /api/policies`; remove one at `DELETE /api/policies/<source>`.

## Tests

```sh
pytest -q
```

## Layout

`src/ingestion` loads and chunks uploaded policies; `src/retrieval` builds the local vector index; `src/agent` contains parsing, checks, and answer packaging; `templates` and `static` provide the responsive interface. Start with no indexed documents and add the client's policy through the UI.

## Limitations

Useful citations require numbered clauses. Scanned PDFs need OCR before ingestion. This is decision support; confirm eligibility with the insurer and the complete policy wording.
