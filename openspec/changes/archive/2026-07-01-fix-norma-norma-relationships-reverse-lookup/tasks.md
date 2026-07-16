## 1. Reverse lookup construction

- [x] 1.1 Add `_build_reverse_lookup(session)` function in `src/enrich/norms.py` that queries the first chunk (split=0) of each Norma and returns `dict[(tipo, numero, ano)] → id_norma`
- [x] 1.2 Filter out non-Legislação documents in the query: exclude `id_norma` starting with `not-` or `pag-` and exclude chunks whose text does not begin with a parseable norm header
- [x] 1.3 Use `parse_citations(text)` from `src/evaluation/metrics.py` to extract the first Citation (auto-identity) from each chunk header
- [x] 1.4 Normalize the lookup keys: tipo via NFKD + lower + strip; numero via `str.lstrip('0') or '0'`; ano as integer
- [x] 1.5 Log the lookup size and any collisions (same key → multiple id_norma) with a warning, keeping the last id_norma in case of collision

## 2. Regex type capture

- [x] 2.1 Change `NORMA_TYPES` in `src/enrich/patterns.py` from non-capturing `(?:...)` to capturing `(...)`
- [x] 2.2 Update `_extract_matches` to return `set[tuple[str, str]]` of `(tipo, numero_raw)` instead of `set[str]`
- [x] 2.3 Adjust the regex group index handling — after making NORMA_TYPES capturing, `match.group(1)` is tipo and `match.group(2)` is numero_raw
- [x] 2.4 Update `extract_norma_references` to return dict values as `list[tuple[str, str]]` instead of `list[str]`
- [x] 2.5 Verify no other callers of `_extract_matches` or `extract_norma_references` exist outside `norms.py`

## 3. Resolution integration

- [x] 3.1 Add `_normalize_tipo(tipo_raw)` helper in `src/enrich/norms.py` that applies NFKD + remove combining marks + lower (same logic as `_norm_text` in `metrics.py`)
- [x] 3.2 Add `_parse_norma_number(numero_raw)` helper that splits `"74/1983"` → `("74", 1983)` and `"10.261"` → `("10.261", None)`
- [x] 3.3 Add `_resolve_ref(tipo, numero_raw, reverse_lookup)` helper that returns the real `id_norma` or `None`
- [x] 3.4 Modify `_batch_create_relationships` to accept `reverse_lookup` and resolve each pair before MERGE
- [x] 3.5 Build the reverse lookup once in `create_norma_norma_relationships` before the main loop and pass it to the batch creator
- [x] 3.6 Update `_extract_refs_from_batch` to handle the new `(tipo, numero_raw)` tuple format from `extract_norma_references`

## 4. Statistics and logging

- [x] 4.1 Extend the `stats` dict in `create_norma_norma_relationships` with three new counters per relationship type: `resolved_via_lookup`, `fallback_canonical`, `unresolved_skipped`
- [x] 4.2 Increment the appropriate counter in `_batch_create_relationships` based on which path resolved each pair
- [x] 4.3 Update the final stats print to show all three counters per relationship type (ALTERA, REVOGA, SUPERSEEDS)
- [x] 4.4 Keep the existing dropped-counter log line for backward compatibility, marked as deprecated

## 5. Verification

- [x] 5.1 Manually run the pipeline against the live Neo4j and confirm ALTERA/REVOGA/SUPERSEEDS counts are non-zero (139 rels criadas)
- [x] 5.2 Spot-check 5 random created relationships via Cypher to confirm they point to real Norma nodes (0 phantoms)
- [x] 5.3 Confirm the log shows `resolved_via_lookup > 0` and that most citations resolve through the lookup rather than the fallback (138 lookup vs 1 canonical)
- [x] 5.4 Run `python -c "from src.enrich.patterns import extract_norma_references; print(extract_norma_references('altera a Resolução 74/1983'))"` to confirm the new tuple format (output: `[('Resolução', '74/1983')]`)
- [x] 5.5 Run `python scripts/build_norma_lookup.py --force` to confirm `norma_lookup.json` regeneration still works (32.86%, 8.703/26.485, 7.64s)
