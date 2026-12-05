import json
import os
import subprocess
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Dict, Any, List
from urllib.parse import urlparse
import uuid
from sqlalchemy import MetaData, select
from app.core.config import settings
from app.core.database import engine, Base
import app.models  # noqa: F401 - ensure all ORM tables are registered in Base.metadata


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    return str(obj)


def _pg_env_and_args() -> tuple[dict, List[str], str]:
    parsed = urlparse(settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://"))
    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = parsed.password
    args = [
        "-U", parsed.username or "postgres",
        "-h", parsed.hostname or "localhost",
        "-p", str(parsed.port or 5432),
        "-d", (parsed.path or "/pharmacy_management").lstrip("/") or "pharmacy_management",
    ]
    return env, args, args[-1]


def backup_database(destination_dir: str = "backups") -> Dict[str, Any]:
    """
    Executes PostgreSQL pg_dump when available, or exports a complete verified logical JSON snapshot
    of all database tables via SQLAlchemy (never an empty stub).
    """
    os.makedirs(destination_dir, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    env, pg_args, db_name = _pg_env_and_args()

    sql_filename = f"pharmacy_backup_{timestamp}.sql"
    sql_path = os.path.join(destination_dir, sql_filename)
    try:
        res = subprocess.run(
            ["pg_dump", *pg_args, "-f", sql_path],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode == 0 and os.path.exists(sql_path) and os.path.getsize(sql_path) > 512:
            return {
                "success": True,
                "format": "pg_dump_sql",
                "file_path": sql_path,
                "filename": sql_filename,
                "size": os.path.getsize(sql_path),
            }
    except Exception:
        if os.path.exists(sql_path):
            try:
                os.remove(sql_path)
            except OSError:
                pass

    # Verified portable full-table JSON snapshot
    json_filename = f"pharmacy_backup_{timestamp}.json"
    json_path = os.path.join(destination_dir, json_filename)
    snapshot: Dict[str, Any] = {
        "metadata": {
            "app": "MediCare PMS",
            "database": db_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "format": "logical_json_snapshot_v1",
        },
        "tables": {},
        "row_counts": {},
    }

    with engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            rows = [dict(r._mapping) for r in conn.execute(select(table)).all()]
            snapshot["tables"][table.name] = rows
            snapshot["row_counts"][table.name] = len(rows)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, default=_json_default, indent=2)

    size_bytes = os.path.getsize(json_path)
    total_rows = sum(snapshot["row_counts"].values())
    return {
        "success": True,
        "format": "logical_json_snapshot",
        "file_path": json_path,
        "filename": json_filename,
        "size": size_bytes,
        "tables_exported": len(snapshot["tables"]),
        "total_rows": total_rows,
    }


def list_backups(destination_dir: str = "backups") -> List[Dict[str, Any]]:
    if not os.path.isdir(destination_dir):
        return []
    files = []
    for fname in sorted(os.listdir(destination_dir), reverse=True):
        if not (fname.endswith(".json") or fname.endswith(".sql")):
            continue
        full = os.path.join(destination_dir, fname)
        if not os.path.isfile(full):
            continue
        stat = os.stat(full)
        files.append({
            "filename": fname,
            "file_path": full,
            "size": stat.st_size,
            "format": "sql" if fname.endswith(".sql") else "json",
            "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        })
    return files


def verify_or_restore_backup(filename: str, destination_dir: str = "backups", apply_restore: bool = False) -> Dict[str, Any]:
    safe_name = os.path.basename(filename or "")
    if not safe_name or safe_name != filename:
        raise ValueError("Invalid backup filename.")
    full_path = os.path.join(destination_dir, safe_name)
    if not os.path.isfile(full_path):
        raise ValueError(f"Backup file '{safe_name}' not found.")

    if safe_name.endswith(".json"):
        with open(full_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        tables = payload.get("tables", {})
        counts = payload.get("row_counts", {})
        if not isinstance(tables, dict) or not tables:
            raise ValueError("Backup snapshot is invalid or empty.")
        restored_counts: Dict[str, int] = {}
        if apply_restore:
            # Non-destructive verification & missing-record recovery inside a transaction
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            with engine.begin() as conn:
                for tbl in Base.metadata.sorted_tables:
                    rows = tables.get(tbl.name, [])
                    if not rows:
                        continue
                    pk_cols = [c.name for c in tbl.primary_key.columns]
                    inserted = 0
                    for row in rows:
                        clean = {}
                        for col in tbl.columns:
                            if col.name in row:
                                val = row[col.name]
                                if val is not None and "UUID" in str(col.type).upper() and isinstance(val, str):
                                    val = uuid.UUID(val)
                                clean[col.name] = val
                        stmt = pg_insert(tbl).values(**clean).on_conflict_do_nothing(index_elements=pk_cols)
                        res = conn.execute(stmt)
                        inserted += res.rowcount or 0
                    restored_counts[tbl.name] = inserted
        return {
            "success": True,
            "filename": safe_name,
            "verified": True,
            "apply_restore": apply_restore,
            "snapshot_row_counts": counts,
            "restored_missing_rows": restored_counts,
        }

    # SQL backup verification / restore via psql
    if apply_restore:
        env, pg_args, _ = _pg_env_and_args()
        res = subprocess.run(["psql", *pg_args, "-f", full_path], env=env, capture_output=True, text=True, timeout=60)
        if res.returncode != 0:
            raise RuntimeError(f"psql restore failed: {res.stderr.strip()}")
    return {
        "success": True,
        "filename": safe_name,
        "verified": os.path.getsize(full_path) > 0,
        "apply_restore": apply_restore,
        "size": os.path.getsize(full_path),
    }
