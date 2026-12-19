"""Run on the lab VM. Read the managed secret only through stdin."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def batch_schema():
    cid = subprocess.check_output(["sudo", "docker", "create", "moduply:lab"], text=True).strip()
    try:
        with tempfile.TemporaryDirectory() as folder:
            jar = Path(folder) / "app.jar"
            subprocess.run(["sudo", "docker", "cp", cid + ":/app/app.jar", str(jar)], check=True)
            with zipfile.ZipFile(jar) as app:
                core, = [p for p in app.namelist() if p.startswith("BOOT-INF/lib/spring-batch-core-")]
                with zipfile.ZipFile(io.BytesIO(app.read(core))) as batch:
                    return batch.read("org/springframework/batch/core/schema-postgresql.sql").decode()
    finally:
        subprocess.run(["sudo", "docker", "rm", cid], check=True, stdout=subprocess.DEVNULL)


def initialize(host, secret):
    path = Path(".env")
    config = dict(line.split("=", 1) for line in path.read_text().splitlines())
    if config.get("DB_HOST", host) != host:
        sys.exit("Different DB host. Check Terraform state and the VM first.")
    env = dict(os.environ, PGHOST=host, PGDATABASE="moduply", PGSSLMODE="verify-full",
               PGSSLROOTCERT=str(Path("rds.pem").resolve()), PGCONNECT_TIMEOUT="10",
               PGUSER="labowner", PGPASSWORD=secret["password"], LAB_PASS=config["APP_PASSWORD"])
    # On a fresh, empty DB, ordinary index creation allows transactional setup.
    schema = Path("../../src/main/resources/schema.sql").read_text().replace(
        "CREATE INDEX CONCURRENTLY ", "CREATE INDEX ")
    sql = r"""
BEGIN;
SELECT pg_advisory_xact_lock(42001);
SELECT NOT EXISTS (SELECT FROM pg_roles WHERE rolname='labapp') AS new_role \gset
\getenv password LAB_PASS
\if :new_role
CREATE ROLE labapp LOGIN PASSWORD :'password';
\else
ALTER ROLE labapp PASSWORD :'password';
\endif
SELECT to_regclass('public.binary_contents') IS NULL AS fresh,
       to_regclass('public.batch_job_instance') IS NULL AS batch_missing \gset
\if :fresh
""" + schema + r"""
\endif
\if :batch_missing
""" + batch_schema() + r"""
\endif
GRANT USAGE ON SCHEMA public TO labapp;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO labapp;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO labapp;
INSERT INTO contents(id,type,title,description)
VALUES ('00000000-0000-4000-8000-000000000001','movie','Lab fixture','Synthetic only')
ON CONFLICT (id) DO NOTHING;
COMMIT;
"""
    subprocess.run(["psql", "-Xq", "-v", "ON_ERROR_STOP=1"], input=sql, env=env,
                   text=True, check=True)
    if "DB_HOST" not in config:
        with path.open("a") as output:
            print("DB_HOST=" + host, file=output)


if __name__ == "__main__":
    initialize(sys.argv[1], json.load(sys.stdin))
