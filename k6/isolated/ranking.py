"""PostgreSQL-only comparison. No connection or target arguments."""
import csv
import datetime as dt
import re
import statistics
import time

from experiment import stats
from run import db, docker, here, prefix, root, sql

out = root/'build'/'ranking'/dt.datetime.now().strftime('%Y%m%d-%H%M%S')
columns = 'p.id,p.created_at,p.description,p.owner_id,p.title,p.updated_at'
order = '(SELECT count(s.id) FROM playlist_subscriptions s WHERE s.playlist_id=p.id)'
page = f'SELECT {columns} FROM playlists p '
queries = {
    'current': page+f'ORDER BY {order} DESC,p.id LIMIT 21',
    'grouped': page+'''LEFT JOIN (SELECT playlist_id,count(id) AS n FROM playlist_subscriptions
        GROUP BY playlist_id) s ON s.playlist_id=p.id ORDER BY coalesce(s.n,0) DESC,p.id LIMIT 21''',
    'stored': page+'ORDER BY p.subscriber_count DESC,p.id LIMIT 21',
}
queries['indexed']=queries['stored']


def save(name, row):
    with (out/(name+'.csv')).open('a',newline='') as f:
        w=csv.DictWriter(f,fieldnames=row.keys(),lineterminator='\n')
        if not f.tell():
            w.writeheader()
        w.writerow(row)
    print(name,*row.values())


def tables(mode):
    # Rebuild only our private copies before each comparison.
    extra = '' if mode in ('current','grouped') else 'ALTER TABLE trial.playlists ADD COLUMN subscriber_count bigint NOT NULL CHECK(subscriber_count>=0);'
    counts = ',coalesce(s.n,0)' if extra else ''
    index = 'CREATE INDEX rank_idx ON trial.playlists(subscriber_count DESC,id ASC);' if mode=='indexed' else ''
    sql(f"""DROP SCHEMA IF EXISTS trial CASCADE;
        CREATE SCHEMA trial;
        CREATE TABLE trial.playlists (LIKE public.playlists INCLUDING ALL,
            FOREIGN KEY(owner_id) REFERENCES public.users(id) ON DELETE CASCADE);
        ALTER TABLE trial.playlists DROP COLUMN subscriber_count;
        {extra}
        CREATE TABLE trial.playlist_subscriptions (LIKE public.playlist_subscriptions INCLUDING ALL,
            FOREIGN KEY(playlist_id) REFERENCES trial.playlists(id) ON DELETE CASCADE,
            FOREIGN KEY(subscriber_id) REFERENCES public.users(id) ON DELETE CASCADE);
        INSERT INTO trial.playlists SELECT p.id,p.owner_id,p.title,p.description,p.created_at,p.updated_at{counts} FROM public.playlists p
          LEFT JOIN (SELECT playlist_id,count(*) n FROM public.playlist_subscriptions
          GROUP BY playlist_id) s ON s.playlist_id=p.id ORDER BY p.created_at DESC;
        INSERT INTO trial.playlist_subscriptions SELECT * FROM public.playlist_subscriptions;
        {index}
        VACUUM ANALYZE trial.playlists;
        VACUUM ANALYZE trial.playlist_subscriptions;""")


def bench(script, clients, n):
    # Sample waiters from a separate connection while pgbench runs.
    shell = r"""set -eu
cd "$(mktemp -d)"
cat > workload
export PGUSER=postgres PGDATABASE=playlist_fixture PGOPTIONS='-c search_path=trial,public -c statement_timeout=5000 -c lock_timeout=2000'
echo "SELECT count(*),count(*) FILTER(WHERE wait_event_type='Lock') FROM pg_stat_activity WHERE application_name='pgbench';
\watch 0.005" > sample
psql -XAtq -f sample > waits 2>/dev/null &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
timeout 45 pgbench -n -M prepared -D flip=0 -c "$1" -j "$1" -t "$2" -l -f workload -U postgres playlist_fixture
kill "$pid" || true
wait "$pid" || true
echo LOG
cat pgbench_log.*
echo WAITS
cat waits"""
    raw=docker('exec','-i',db,'sh','-c',shell,'test',str(clients),str(n),stdin=script+'\n')
    header,logs=raw.split('LOG\n')
    logs,waits=logs.split('WAITS')
    records=sorted(tuple(map(int,x.split()[:3])) for x in logs.splitlines() if x.strip())
    times=[duration/1000 for _,_,duration in records]
    assert len(times)==clients*n
    tps=float(re.search(r'tps = ([\d.]+)',header)[1])
    samples=[int(b) for a,b in re.findall(r'(?m)^(\d+)\|(\d+)$',waits) if int(a)]
    return times,round(tps,1),samples


def write_sql(mode, hot):
    target = '100' if hot else '100 + :client_id * 100'
    add="INSERT INTO playlist_subscriptions(id,playlist_id,subscriber_id) VALUES(gen_random_uuid(),fixture_id('p',:dest),fixture_id('w',:client_id))"
    remove="DELETE FROM playlist_subscriptions WHERE playlist_id=fixture_id('p',:dest) AND subscriber_id=fixture_id('w',:client_id)"
    def change(q,delta):
        if mode=='current':
            return q+';'
        return f"""WITH changed AS ({q} RETURNING playlist_id)
UPDATE playlists p SET subscriber_count=subscriber_count{delta} FROM changed c WHERE p.id=c.playlist_id;"""
    return rf"""\set dest {target}
\set flip 1 - :flip
\if :flip = 1
{change(add,'+1')}
\else
{change(remove,'-1')}
\endif"""


def compare():
    sql((root/'src/main/resources/schema.sql').read_text())
    sql("""INSERT INTO users(id,email,name) SELECT md5('u'||i)::uuid,'u'||i||'@fixture.invalid','Fixture'
        FROM generate_series(1,4) i;"""+(here/'seed.sql').read_text()+(here/'grow.sql').read_text()+"""
        SELECT add_lists(71,70000);
        INSERT INTO users(id,email,name) SELECT fixture_id('w',i),'w'||i||'@fixture.invalid','Writer'
        FROM generate_series(0,7) i;""")
    use='SET search_path=trial,public; '
    expected=sql(queries['current']+';')
    assert len(expected.splitlines())==21
    for mode,q in queries.items():
        tables(mode)
        assert sql(use+q+';')==expected
        print('Reading',mode)
        (out/(mode+'.txt')).write_text(sql(use+'EXPLAIN (ANALYZE,BUFFERS) '+q+';')+'\n')
        bench(q+';',1,5)
        times,_,_=bench(q+';',1,60)
        total,_,_=bench('SELECT count(id) FROM playlists;',1,60)
        save('read',dict(mode=mode,**dict(zip(['mean','p50','p95','p99','max'],stats(times))),
                         total_ms=stats(total)[0],index_bytes=sql("SELECT coalesce(pg_relation_size(to_regclass('trial.rank_idx')),0);")))
    for i in range(3):
        modes=['current','stored','indexed']
        for hot in [False,True]:
            for mode in modes[i:]+modes[:i]:
                tables(mode)
                script=write_sql(mode,hot)
                bench(script,8,20)
                before=sql("SELECT pg_current_wal_insert_lsn();")
                snap="SELECT n_tup_upd,n_tup_hot_upd FROM pg_stat_user_tables WHERE schemaname='trial' AND relname='playlists';"
                a,b=map(int,sql(snap).split('|'))
                times,tps,wait=bench(script,8,1001)
                wal=int(sql(f"SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(),'{before}');"))
                c,d=map(int,sql(snap).split('|'))
                assert c-a==(0 if mode=='current' else 8008)
                assert sql(use+'SELECT count(*) FROM playlist_subscriptions;')=='70010'
                if mode!='current':
                    assert sql(use+"""SELECT count(*) FROM playlists p LEFT JOIN
                        (SELECT playlist_id,count(*) n FROM playlist_subscriptions GROUP BY playlist_id) s
                        ON p.id=s.playlist_id WHERE subscriber_count<>coalesce(n,0);""")=='0'
                ins=[x for j,x in enumerate(times) if (j%1001)%2==0]
                cancels=[x for j,x in enumerate(times) if (j%1001)%2==1]
                save('write',dict(run=i+1,hot=int(hot),mode=mode,tps=tps,
                    **dict(zip(['mean','p50','p95','p99','max'],stats(times))),
                    insert_p95=stats(ins)[2],cancel_p95=stats(cancels)[2],wal_B=round(wal/8008),hot_updates=d-b,samples=len(wait),
                    wait_avg=round(statistics.mean(wait),2) if wait else None,wait_max=max(wait,default=0)))


if __name__=='__main__':
    out.mkdir(parents=True,exist_ok=False)
    print(out)
    docker('network','create','--internal',prefix)
    cid=None
    try:
        cid=docker('run','--pull=never','-d','--name',db,'--network',prefix,'-e','POSTGRES_PASSWORD',
                   '-e','POSTGRES_DB=playlist_fixture','--tmpfs','/var/lib/postgresql:rw,size=1536m',
                   'postgres:18.6-bookworm','postgres','-c','log_min_error_statement=panic')
        for _ in range(45):
            if 'accepting connections' in docker('exec',db,'sh','-c','pg_isready -h 127.0.0.1 || true'):
                break
            time.sleep(1)
        assert sql('SELECT current_database();')=='playlist_fixture' and not docker('port',cid)
        print(sql('SHOW server_version;'))
        compare()
    finally:
        if cid:
            docker('rm','-fv',cid)
        docker('network','rm',prefix)
        print('Removed private database and network')
