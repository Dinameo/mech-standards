"""Deterministic SQLite knowledge-base builder & Hybrid FTS5 BM25 clause search."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from importlib import resources
from pathlib import Path
from typing import Any

_VIETNAMESE_D_TABLE = str.maketrans({"đ": "d", "Đ": "D"})


def fold_vietnamese(text: str) -> str:
    """Fold Vietnamese diacritics and đ/Đ -> d/D for diacritic-insensitive FTS5 matching."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", text.translate(_VIETNAMESE_D_TABLE))
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")

_CODE_PATTERN = re.compile(
    r"\b(?:TCVN|ISO|ASME|BS)\s+[A-Z]?\d+(?:[.\-]\d+)*(?::\d{4})?\b",
    re.IGNORECASE,
)


def normalize_code(text: str) -> str:
    """Normalize a standard code string for canonical lookup."""
    s = text.strip().upper()
    s = re.sub(r"\s+", " ", s)
    # Normalize "TCVN 2 - 74" -> "TCVN 2-74", "ISO 2768 - 2" -> "ISO 2768-2"
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s*:\s*", ":", s)
    return s


def _read_data_json(filename: str) -> tuple[bytes, dict[str, Any]]:
    raw = resources.files("mech_standards.data").joinpath(filename).read_bytes()
    return raw, json.loads(raw.decode("utf-8"))


def _compute_data_fingerprint() -> str:
    h = hashlib.sha256()
    h.update(b"fts5_schema_v2_vn_fold")
    for name in ("standards_registry.json", "clauses_corpus.json"):
        raw, _ = _read_data_json(name)
        h.update(name.encode("utf-8"))
        h.update(raw)
    return h.hexdigest()[:12]


def get_default_db_path() -> Path:
    """Return a clean user-cache path for the deterministic SQLite knowledge base."""
    env_path = os.environ.get("MECH_STANDARDS_DB_PATH")
    if env_path:
        return Path(env_path)
    fp = _compute_data_fingerprint()
    cache_root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache")
    cache_dir = cache_root / "mech-standards"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"standards_{fp}.db"


def build_database(db_path: Path | str | None = None, rebuild: bool = False) -> Path | str:
    """Deterministically build (or reuse cached) SQLite DB with relational + FTS5 tables."""
    target: Path | str = get_default_db_path() if db_path is None else db_path
    is_memory = str(target) == ":memory:"
    if not is_memory:
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not rebuild:
            return target
        if target.exists() and rebuild:
            target.unlink()

    conn = sqlite3.connect(str(target))
    try:
        _populate_connection(conn)
        conn.commit()
    finally:
        conn.close()
    return target


def _populate_connection(conn: sqlite3.Connection) -> None:
    _, registry = _read_data_json("standards_registry.json")
    _, corpus = _read_data_json("clauses_corpus.json")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS standards (
            code TEXT PRIMARY KEY,
            norm_code TEXT NOT NULL,
            year TEXT,
            title_vi TEXT NOT NULL,
            title_en TEXT NOT NULL,
            domain TEXT NOT NULL,
            system TEXT NOT NULL,
            status_vn TEXT NOT NULL,
            iso_equivalent TEXT,
            latest_iso TEXT,
            iso_status TEXT,
            replaces_json TEXT NOT NULL,
            replaced_by_json TEXT NOT NULL,
            aliases_json TEXT NOT NULL,
            warnings_json TEXT NOT NULL,
            official_urls_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_standards_norm ON standards(norm_code);
        CREATE INDEX IF NOT EXISTS idx_standards_domain ON standards(domain);
        CREATE INDEX IF NOT EXISTS idx_standards_system ON standards(system);

        CREATE TABLE IF NOT EXISTS standard_aliases (
            norm_alias TEXT NOT NULL,
            canonical_code TEXT NOT NULL,
            PRIMARY KEY (norm_alias, canonical_code),
            FOREIGN KEY (canonical_code) REFERENCES standards(code)
        );
        CREATE INDEX IF NOT EXISTS idx_aliases_norm ON standard_aliases(norm_alias);

        CREATE TABLE IF NOT EXISTS clauses (
            clause_id TEXT PRIMARY KEY,
            standard_code TEXT NOT NULL,
            norm_standard_code TEXT NOT NULL,
            iso_code TEXT,
            norm_iso_code TEXT,
            clause_ref TEXT NOT NULL,
            system TEXT NOT NULL,
            domain TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_clauses_system ON clauses(system);
        CREATE INDEX IF NOT EXISTS idx_clauses_domain ON clauses(domain);

        CREATE VIRTUAL TABLE IF NOT EXISTS clauses_fts USING fts5(
            clause_id UNINDEXED,
            standard_code,
            iso_code,
            title,
            content,
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )

    for entry in registry["standards"]:
        code = entry["code"]
        norm = normalize_code(code)
        aliases = entry.get("aliases", [])
        conn.execute(
            """
            INSERT OR REPLACE INTO standards (
                code, norm_code, year, title_vi, title_en, domain, system, status_vn,
                iso_equivalent, latest_iso, iso_status, replaces_json, replaced_by_json,
                aliases_json, warnings_json, official_urls_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                norm,
                entry.get("year"),
                entry["title_vi"],
                entry["title_en"],
                entry["domain"],
                entry["system"],
                entry["status_vn"],
                entry.get("iso_equivalent"),
                entry.get("latest_iso"),
                entry.get("iso_status"),
                json.dumps(entry.get("replaces", []), ensure_ascii=False),
                json.dumps(entry.get("replaced_by", []), ensure_ascii=False),
                json.dumps(aliases, ensure_ascii=False),
                json.dumps(entry.get("warnings", []), ensure_ascii=False),
                json.dumps(entry.get("official_urls", []), ensure_ascii=False),
            ),
        )
        # Register canonical code + all aliases + stripped year form
        all_alias_forms = {norm, norm.replace(":", " "), norm.replace("-", " ")}
        for a in aliases:
            na = normalize_code(a)
            all_alias_forms.add(na)
            all_alias_forms.add(na.replace(":", " "))
        for alias_norm in all_alias_forms:
            conn.execute(
                "INSERT OR IGNORE INTO standard_aliases (norm_alias, canonical_code) VALUES (?, ?)",
                (alias_norm, code),
            )

    for c in corpus["clauses"]:
        iso_code = c.get("iso_code") or ""
        conn.execute(
            """
            INSERT OR REPLACE INTO clauses (
                clause_id, standard_code, norm_standard_code, iso_code, norm_iso_code,
                clause_ref, system, domain, title, content
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c["clause_id"],
                c["standard_code"],
                normalize_code(c["standard_code"]),
                iso_code or None,
                normalize_code(iso_code) if iso_code else None,
                c["clause_ref"],
                c["system"],
                c["domain"],
                c["title"],
                c["content"],
            ),
        )
        conn.execute(
            """
            INSERT INTO clauses_fts (clause_id, standard_code, iso_code, title, content)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                c["clause_id"],
                fold_vietnamese(c["standard_code"]),
                fold_vietnamese(iso_code),
                fold_vietnamese(c["title"]),
                fold_vietnamese(c["content"]),
            ),
        )


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a read-ready SQLite connection, building the cached DB on first use."""
    if db_path == ":memory:":
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        _populate_connection(conn)
        return conn
    built = build_database(db_path=db_path, rebuild=False)
    conn = sqlite3.connect(str(built))
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_standard_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "code": row["code"],
        "year": row["year"],
        "title_vi": row["title_vi"],
        "title_en": row["title_en"],
        "domain": row["domain"],
        "system": row["system"],
        "status_vn": row["status_vn"],
        "iso_equivalent": row["iso_equivalent"],
        "latest_iso": row["latest_iso"],
        "iso_status": row["iso_status"],
        "replaces": json.loads(row["replaces_json"]),
        "replaced_by": json.loads(row["replaced_by_json"]),
        "aliases": json.loads(row["aliases_json"]),
        "warnings": json.loads(row["warnings_json"]),
        "official_urls": json.loads(row["official_urls_json"]),
    }


def query_standard_by_code(
    code_or_query: str,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Resolve a standard code (exact, alias, or fuzzy fallback) from SQLite."""
    norm = normalize_code(code_or_query)
    if not norm:
        raise ValueError("Standard code/query must not be empty.")

    conn = get_connection(db_path)
    try:
        # 1. Exact canonical code match
        row = conn.execute(
            "SELECT * FROM standards WHERE norm_code = ?", (norm,)
        ).fetchone()
        if row:
            return {
                "found": True,
                "match_type": "exact",
                "query": code_or_query,
                "standard": _row_to_standard_dict(row),
                "related": [],
            }

        # 2. Exact alias match
        alias_rows = conn.execute(
            """
            SELECT s.* FROM standards s
            JOIN standard_aliases a ON s.code = a.canonical_code
            WHERE a.norm_alias = ?
            ORDER BY CASE s.status_vn
                WHEN 'non_mechanical_trap' THEN 0
                WHEN 'active' THEN 1
                WHEN 'legacy_active' THEN 2
                WHEN 'not_adopted' THEN 3
                ELSE 4
            END
            """,
            (norm,),
        ).fetchall()
        if alias_rows:
            primary = _row_to_standard_dict(alias_rows[0])
            related = [_row_to_standard_dict(r) for r in alias_rows[1:]]
            return {
                "found": True,
                "match_type": "alias",
                "query": code_or_query,
                "standard": primary,
                "related": related,
            }

        # 3. Prefix / substring fallback on code or titles
        like_pat = f"%{norm}%"
        like_raw = f"%{code_or_query.strip()}%"
        fuzzy_rows = conn.execute(
            """
            SELECT * FROM standards
            WHERE norm_code LIKE ?
               OR UPPER(iso_equivalent) LIKE ?
               OR UPPER(latest_iso) LIKE ?
               OR LOWER(title_en) LIKE LOWER(?)
               OR LOWER(title_vi) LIKE LOWER(?)
            LIMIT 5
            """,
            (like_pat, like_pat, like_pat, like_raw, like_raw),
        ).fetchall()
        if fuzzy_rows:
            return {
                "found": False,
                "match_type": "suggestions",
                "query": code_or_query,
                "standard": None,
                "suggestions": [_row_to_standard_dict(r) for r in fuzzy_rows],
            }

        return {
            "found": False,
            "match_type": "not_found",
            "query": code_or_query,
            "standard": None,
            "suggestions": [],
        }
    finally:
        conn.close()


def _normalize_system_filter(system: str | None) -> str | None:
    if not system:
        return None
    s = system.strip().upper()
    if s in {"ISO", "TCVN", "TCVN/ISO", "ISO/TCVN"}:
        return "TCVN/ISO"
    if s == "ASME":
        return "ASME"
    if s == "BS":
        return "BS"
    if s in {"ALL", "ANY"}:
        return None
    raise ValueError(f"Unsupported system filter '{system}'. Use 'TCVN/ISO', 'ISO', 'ASME', or 'BS'.")


def _build_fts_query(query: str) -> str:
    folded = fold_vietnamese(query)
    tokens = re.findall(r"[\w]+", folded, flags=re.UNICODE)
    if not tokens:
        return ""
    # Use OR between quoted tokens so multi-term natural queries recall cleanly,
    # while bm25() ranks clauses matching MORE tokens higher.
    safe_tokens = [f'"{t}"' for t in tokens if len(t) >= 1]
    return " OR ".join(safe_tokens)


def search_clauses(
    query: str,
    system: str | None = None,
    domain: str | None = None,
    limit: int = 5,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Hybrid FTS5 BM25 clause search with exact standard-code boosting and system filtering."""
    if not query or not query.strip():
        raise ValueError("Search query must not be empty.")
    if limit < 1 or limit > 50:
        raise ValueError("limit must be between 1 and 50.")

    sys_filter = _normalize_system_filter(system)
    fts_expr = _build_fts_query(query)
    if not fts_expr:
        raise ValueError("Search query contains no searchable terms.")

    # Extract any standard codes mentioned in query for exact-code boost
    extracted_codes = [normalize_code(m.group(0)) for m in _CODE_PATTERN.finditer(query)]

    conn = get_connection(db_path)
    try:
        where_clauses = ["clauses_fts MATCH ?"]
        params: list[Any] = [fts_expr]
        if sys_filter:
            where_clauses.append("c.system = ?")
            params.append(sys_filter)
        if domain:
            where_clauses.append("LOWER(c.domain) = LOWER(?)")
            params.append(domain.strip())

        sql = f"""
            SELECT
                c.clause_id,
                c.standard_code,
                c.norm_standard_code,
                c.iso_code,
                c.norm_iso_code,
                c.clause_ref,
                c.system,
                c.domain,
                c.title,
                c.content,
                bm25(clauses_fts, 0.0, 2.0, 2.0, 3.0, 1.0) AS bm25_score
            FROM clauses_fts
            JOIN clauses c ON c.clause_id = clauses_fts.clause_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY bm25_score ASC
            LIMIT 50
        """
        rows = conn.execute(sql, params).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            # SQLite bm25() is negative (more negative = better relevance).
            # Convert to positive base relevance score and apply exact-code boost.
            base_score = -float(r["bm25_score"])
            code_boost = 0.0
            norm_std = r["norm_standard_code"] or ""
            norm_iso = r["norm_iso_code"] or ""
            for ec in extracted_codes:
                if ec == norm_std or (norm_iso and ec == norm_iso):
                    code_boost += 25.0
                elif (norm_std and norm_std.startswith(ec)) or (norm_iso and norm_iso.startswith(ec)):
                    code_boost += 15.0
                elif ec in norm_std or (norm_iso and ec in norm_iso):
                    code_boost += 8.0

            final_score = round(base_score + code_boost, 4)
            results.append(
                {
                    "clause_id": r["clause_id"],
                    "standard_code": r["standard_code"],
                    "iso_code": r["iso_code"],
                    "clause_ref": r["clause_ref"],
                    "system": r["system"],
                    "domain": r["domain"],
                    "title": r["title"],
                    "content": r["content"],
                    "bm25_raw": round(float(r["bm25_score"]), 4),
                    "code_boost": code_boost,
                    "score": final_score,
                }
            )

        results.sort(key=lambda item: item["score"], reverse=True)
        return {
            "query": query,
            "system_filter": sys_filter,
            "domain_filter": domain,
            "extracted_codes": extracted_codes,
            "total_hits": len(results),
            "results": results[:limit],
        }
    finally:
        conn.close()
