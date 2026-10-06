# Design

## Context

See `proposal.md` for motivation and `specs/turn-evidence/spec.md`, `specs/corpus-statistics/spec.md` and `specs/ui-query/spec.md` for behavioral contracts. The current retrieval paths do not share one identity convention: the hybrid path uses `id` for a chunk, chunks expose `id_norma`, and the semantic fallback can mix the meanings of `id`. `src/retrieval/ranking.py` replaces a duplicate with the higher-scoring candidate without merging absent normative metadata. Gradio 6.12 preserves a message's `id` and log, but postprocessing discards arbitrary payload fields; therefore evidence must live in session state rather than be embedded as arbitrary message data. Current topology analysis is an offline JSON-producing workflow, while legislative coverage queries Neo4j, filters `pag-`/`not-` identifiers, combines evaluation JSON and hardcodes a corpus total.

## Goals / Non-Goals

**Goals:**
- Normalize retrieval outputs into stable turn evidence without changing retrieval ranking.
- Keep evidence associated with its assistant message through session state.
- Reuse the existing Neo4j connection/query conventions for live corpus counts.
- Keep the count reader callable by the UI without introducing a separate HTTP service.

**Non-Goals:**
- Implement the persistent visual Trilho panel; it is a future change.
- Rework offline topological analysis or its report outputs.
- Add dependencies, alter retrieval scoring, or retain the hardcoded total or evaluation-JSON counts as live corpus data.

## Decisions

1. **Normalize source-specific identity at the evidence boundary.** Map each retrieval path's known normative identifier to `norma_id` and carry a distinct `chunk_id` only when available. Do not infer either identity from an ambiguous `id` after path-specific conversion. This avoids modifying the meanings expected by existing retrievers while giving evidence consumers one explicit contract; replacing all internal `id` conventions would be a broader, riskier change.

2. **Merge metadata only when a higher-score duplicate replaces the current winner.** Keep the existing score comparison and winner selection; copy `norma_tipo`, `norma_numero`, and `norma_id` from the losing candidate only where the winner's corresponding value is empty. Do not change scores, select a lower-scoring candidate, or perform an unrelated merge of retrieval metadata. This keeps deduplication behavior stable while preventing loss of available normative identity.

3. **Represent each query outcome explicitly and derive evidence from ranked items.** Build the turn payload with `turn_id`, status, evidence list, and filters used. Use `hybrid_score` when present, otherwise the score of the producing path; truncate only the excerpt to a maximum of 400 characters with an ellipsis on truncation. Keep the full identifiers outside the excerpt. Record the search and known filters for both completed-empty and failed/incomplete queries so the two states cannot be confused downstream.

4. **Use the assistant message ID as the session lookup key.** Put the turn identifier in the message `metadata.id`, then store evidence in session state keyed by that turn/message ID. Do not rely on arbitrary message payload fields, which Gradio 6.12 postprocessing discards. The clear-conversation transition resets chatbot history, context-panel state, and evidence state together. This follows the fields Gradio preserves without duplicating the full evidence payload into message logs.

5. **Serve current counts through a Python reader with an in-memory TTL cache.** Add a graph-analysis query path that reads Neo4j aggregations by type, agency, and source, excludes identifiers beginning `pag-` or `not-`, and returns a generation timestamp with results. A caller in UI construction invokes the reader directly; there is no new HTTP server. Compute theme counts only as an optional `REGULAMENTA` aggregation. Unlike the existing coverage script, do not combine evaluation JSON with these counts or use a fixed total. An in-memory TTL avoids a database query on every UI read while timestamping makes the age of results visible.

6. **Keep implementation work in two independent tracks.** Track A owns UI/session lifecycle, retrieval normalization, ranking metadata merge, and turn-evidence contract. Track B owns graph-analysis Neo4j aggregation, TTL/timestamp output, and the UI caller wiring. Keep the reader's input/output contract in the spec so the tracks can proceed independently; integrate them at the UI call boundary.

## Risks / Trade-offs

- [Mixed `id` semantics vary by retrieval path] → Normalize from the path-specific normative fields at the evidence boundary and test each path independently.
- [A failed query could be mistaken for an empty result] → Set status only from query completion outcome; preserve known query/filter context in both cases.
- [Session evidence may become stale if cleanup omits one state value] → Treat chatbot, context, and evidence state as one clear-conversation transition and verify all three are emptied.
- [Cached counts may lag Neo4j writes until TTL expiry] → Return the generation timestamp alongside values; use one configured TTL and refresh after expiration.
- [The existing coverage script's fixed count and JSON inputs can contaminate live totals] → Keep the live reader independent of evaluation JSON and derive its counts solely from filtered Neo4j results.

## Migration Plan

1. Add the two capability contracts and the `ui-query` cleanup delta before implementation.
2. Implement Track A and Track B against their shared spec contracts, then connect the count reader during UI construction.
3. Deploy without database schema migration or new package dependencies; existing query, retrieval, and offline-analysis entry points remain in place.
4. If rollout must be reverted, revert the UI caller/session integration and new reader together; no persisted schema or cached data migration is required. Keep the ranking merge only if evidence consumers remain enabled, otherwise revert that behavior with the rest of the feature.
