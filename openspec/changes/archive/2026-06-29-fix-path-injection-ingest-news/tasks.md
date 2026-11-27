## 1. Core function

- [x] 1.1 Add `resolve_safe_path()` to `src/utils/sanitize.py` with canonicalization and base-dir confinement
- [x] 1.2 Export `resolve_safe_path` from `src/utils/__init__.py`

## 2. Integrate into ingest_news.py

- [x] 2.1 Import `resolve_safe_path` in `scripts/ingest_news.py`
- [x] 2.2 Replace `open(args.input, ...)` at line 168 with `open(resolve_safe_path(args.input), ...)`

## 3. Verify

- [x] 3.1 Run `python scripts/ingest_news.py --demo --neo4j-password test --dry-run` to confirm demo mode still works
- [x] 3.2 Create a test file and run `python scripts/ingest_news.py --input <test-file> --neo4j-password test --dry-run` to confirm file loading works
- [x] 3.3 Run `python scripts/ingest_news.py --input ../../../etc/passwd --neo4j-password test` and confirm it rejects the path with an error
