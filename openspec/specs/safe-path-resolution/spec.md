## Purpose

Safe path validation for file inputs received from untrusted sources (CLI arguments, LLM-agent invocations). Mitigates path traversal attacks (SonarCloud `pythonsecurity:S8707`) by canonicalizing and confining paths to a base directory.

## Requirements

### Requirement: Safe path resolution confines file access to working directory

The system SHALL provide a `resolve_safe_path()` function that validates file paths from untrusted input against path traversal attacks.

The function SHALL:
- Accept a filename and an optional base directory (defaulting to `os.getcwd()`)
- Canonicalize the resulting path using `os.path.realpath`
- Validate that the canonical path is within the base directory
- Return the canonical path on success
- Raise `ValueError` on paths that escape the base directory

#### Scenario: Relative path within working directory

- **WHEN** `resolve_safe_path("dados/noticias.json")` is called and `dados/noticias.json` exists within the current working directory
- **THEN** the canonical absolute path to `dados/noticias.json` is returned

#### Scenario: Path traversal attempt with ../

- **WHEN** `resolve_safe_path("../../../etc/passwd")` is called
- **THEN** a `ValueError` is raised because the canonical path escapes the base directory

#### Scenario: Absolute path outside working directory

- **WHEN** `resolve_safe_path("/etc/passwd")` is called
- **THEN** a `ValueError` is raised because the canonical path escapes the base directory

#### Scenario: Explicit base directory

- **WHEN** `resolve_safe_path("file.txt", base_dir="/var/data")` is called and `/var/data/file.txt` exists
- **THEN** the canonical path `/var/data/file.txt` is returned

### Requirement: ingest_news CLI validates input path before opening

The `scripts/ingest_news.py` script SHALL use `resolve_safe_path()` to validate the `--input` argument before opening the file.

#### Scenario: Normal input file within working directory

- **WHEN** `python scripts/ingest_news.py --input dados_noticias.json --neo4j-password senha --dry-run` is executed and `dados_noticias.json` exists in the current directory
- **THEN** the script loads and validates the JSON content normally

#### Scenario: Input file outside working directory

- **WHEN** `python scripts/ingest_news.py --input ../../../etc/passwd --neo4j-password senha --dry-run` is executed
- **THEN** the script exits with an error message indicating path rejection (ValueError)
