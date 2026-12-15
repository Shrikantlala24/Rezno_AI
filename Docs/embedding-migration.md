# Migrating ranking embeddings: sentence-transformers → Gemini

Status: **planned, not started** (written 2026-12-15). Do this after the React/FastAPI frontend migration lands.

## Why

- `sentence-transformers` pulls in torch (multi-GB install, slow `uv sync`, heavy Docker image).
- The MiniLM model loads into RAM (hundreds of MB) and needs a download + cold start on first request. This is what broke the free-tier VM budget in the Reflex era.
- Gemini embeddings are a hosted API on the key we already use (`GOOGLE_API_KEY`) and `langchain-google-genai` is already a dependency.

## Current state

All embedding code lives in `backend/rank.py`:

| Piece | Today |
|---|---|
| Model | `SentenceTransformer("all-MiniLM-L6-v2")`, 384-dim, local CPU |
| `embed(texts) -> np.ndarray` | `model.encode(..., normalize_embeddings=True)`; dot product == cosine similarity |
| `rank(papers, query, top_k)` | embeds `"{title}. {summary}"` for every candidate + the query; sorts by `doc_vecs @ query_vec` |
| Warm-up | module import starts a daemon thread that loads the model |

Callers of `embed` / `rank` (the only places that must keep working):

- `backend/pipeline.py` → `rank(candidates, query, top_k)`
- `backend/graph.py` → `embed(...)` for the top-k `SIMILAR_TO` edges between papers
- `backend/evals/evaluate.py` → `rank(...)` (recall metrics; use as the regression check)

The public signatures (`embed`, `rank`) should not change, so nothing else needs editing.

## Target design

Use LangChain's `GoogleGenerativeAIEmbeddings` (from `langchain-google-genai`):

```python
from langchain_google_genai import GoogleGenerativeAIEmbeddings

_embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
```

Per the LangChain docs the model string is `models/gemini-embedding-001` and the key is read from `GOOGLE_API_KEY`.

Planned `rank.py` shape:

```python
def embed_documents(texts) -> np.ndarray   # task type: retrieval document
def embed_query(text) -> np.ndarray        # task type: retrieval query
# keep `embed(texts)` as a thin wrapper for graph.py (symmetric similarity)
```

Always L2-normalize the returned vectors in numpy so the dot product stays cosine similarity.

### Things to verify before coding (not confirmed from the LangChain docs)

The dedicated Python embeddings page was not in the docs mirror, so check these against the current `langchain-google-genai` reference and Google's Gemini API embeddings docs:

1. **Task types.** Gemini embeddings support task types (e.g. retrieval query vs retrieval document). Using the right one per side generally improves retrieval. Confirm the parameter name on `embed_documents` / `embed_query` in the installed version.
2. **Output dimensionality.** Default is large (3072 reported). A smaller `output_dimensionality` (e.g. 768) is supported and cuts payload size and compute; confirm allowed values. Reduced-dimension vectors may not come pre-normalized, which is another reason to normalize ourselves.
3. **Free-tier limits.** Requests per minute / per day and tokens per minute for the embedding model on the free Developer API tier. Look these up in Google AI Studio; they change. Our worst case per search is roughly `num_queries × per_query` candidates (defaults 4 × 10, but the settings allow up to 8 × 200 = 1600 abstracts).
4. **Batch size per request.** The API caps inputs per batch call; chunk accordingly.
5. **Max input length.** Titles + abstracts are short, but check the token limit and truncation behavior.

## Migration steps

1. Add `embed_documents` / `embed_query` to `rank.py` backed by `GoogleGenerativeAIEmbeddings`; chunk batches; retry with exponential backoff on 429/5xx; normalize in numpy.
2. Keep `embed()` as a wrapper so `graph.py` is untouched.
3. Delete the warm-up thread and `warmup_model()`.
4. Remove `sentence-transformers` from `backend/pyproject.toml` and `backend/requirements.txt`; regenerate `uv.lock` (`uv lock`).
5. Keep numpy (still used for the dot products).
6. Optional: an env switch (`EMBEDDING_PROVIDER=gemini|local`) that lazy-imports sentence-transformers only if `local` is chosen, for offline use. Don't install it by default.

## Behavior changes to expect

- **Scores shift.** Gemini cosine scores are on a different scale than MiniLM's. The UI shows `relevance_score` to three decimals per paper (`0.653` style), so displayed numbers will change. Ranking order will also shift somewhat.
- **Network dependency.** Ranking now needs network + a valid key + quota. Failures should surface as a pipeline error (the UI already shows a "Research run failed" notice), not a silent empty result.
- **Latency.** One batched round-trip instead of local compute. Likely faster on a cold start, possibly slower warm for large candidate sets.
- **Privacy.** Paper titles/abstracts and the user's query are sent to Google for embedding (they already go to Gemini for synthesis).

## Verification

1. Record a baseline first: run `python evals/evaluate.py` (and the `--expand` variant if used) on the MiniLM implementation and save the recall numbers.
2. After the swap, rerun the same eval and compare recall@k. Accept only if recall is equal or better, or the regression is understood.
3. Run one end-to-end query through `/api/chat` and confirm: ranked papers returned, graph has `SIMILAR_TO` edges, no 429s at default settings.
4. Run a large query (high `per_query` × `num_queries`) to confirm batching and backoff behave under the free-tier limit.
5. Confirm a fresh `uv sync` no longer installs torch and the install time drops accordingly.

## Rollback

The change is confined to `rank.py` and the dependency files. Reverting those restores MiniLM; no data format or API contract depends on the embedding model.
