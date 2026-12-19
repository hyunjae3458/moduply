"""Local B + B2. Only run.py supplies the isolated app and database."""
import collections
import csv
import datetime as dt
import json
import statistics
import subprocess as sp
import time

from experiment import here, prepare, warm, stats


def save(path, row):
    with path.open('a', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=row.keys(), lineterminator='\n')
        if not f.tell():
            writer.writeheader()
        writer.writerow(row)


def scrape(fetch, port):
    names = ['process_cpu_usage','system_cpu_usage','jvm_memory_used_bytes',
             'jvm_gc_pause_seconds_count','jvm_gc_pause_seconds_sum','tomcat_threads_busy_threads',
             'tomcat_threads_current_threads','tomcat_threads_config_max_threads',
             'http_server_requests_seconds_count','http_server_requests_seconds_sum']
    names += ['hikaricp_connections_'+s for s in
              ('active','idle','pending','max','timeout_total','acquire_seconds_sum',
               'acquire_seconds_count','usage_seconds_sum','usage_seconds_count')]
    data = dict.fromkeys(names)
    for line in fetch(port,'/actuator/prometheus').splitlines():
        name = line.split('{',1)[0].split(' ')[0]
        if name not in data:
            continue
        if name.startswith('http_') and ('uri="/api/playlists"' not in line or 'status="200"' not in line):
            continue
        if name=='jvm_memory_used_bytes' and 'area="heap"' not in line:
            continue
        data[name] = (data[name] or 0) + float(line.split()[-1])
    return data


def collect(path, out, rate):
    points = collections.defaultdict(list)
    with path.open() as f:
        for line in f:
            p=json.loads(line)
            if p['type']=='Point':
                points[p['metric']].append(p['data'])
    def values(key):
        return [p['value'] for p in points[key]]
    statuses=collections.Counter(p['tags']['status'] for p in points['http_reqs'])
    for point,amount in zip(points['read_success_ms'],values('response_body_bytes')):
        save(out/'reads.csv',dict(rps=rate,completed=point['time'],status=point['tags']['status'],
                                  ms=point['value'],bytes=amount))
    reads=values('read_success_ms')
    row=dict(rps=rate,success=len(reads),dropped=sum(values('dropped_iterations')),
             errors=sum(values('read_failed')),statuses=json.dumps(statuses),
             login_ms=round(statistics.mean(values('login_ms')),3) if values('login_ms') else None)
    if len(reads)>1:
        row.update(zip(('mean','p50','p95','p99','max'),stats(reads)))
    save(out/'summary.csv',row)
    print(row)
    return (statuses=={'200':rate*60+4} and len(reads)==rate*60 and not row['dropped']
            and set(values('page_items'))=={20} and set(values('playlist_content_items'))=={100})


def run_steps(tmp, web, metrics, auth, sql, fetch, k6, env, out, docker, db, compare=False):
    out.mkdir(parents=True,exist_ok=False)
    print('Results',out.name)
    prepare(sql,'full')
    prepare(sql,'medium')
    prepare(sql,'large')
    assert sql('SELECT count(*) FROM playlist_contents;')=='350000'
    warm(web,auth,70000,100)
    if compare:
        warm(web,auth,70000,100,'subscribeCount')
    steps = ([(4,s) for s in ('updatedAt','subscribeCount','subscribeCount','updatedAt')]
             if compare else [(r,'updatedAt') for r in (1,2,4,8,10,20,30)])
    folder=out
    for i,(rate,order) in enumerate(steps,1):
        if compare:
            out=folder/f'{i}-{order}'
            out.mkdir()
            print(out.name)
        sql('SELECT pg_stat_statements_reset();')
        path=tmp/f'{rate}.json'
        settings=dict(env, **auth, BASE_URL=f'http://127.0.0.1:{web}', APPROVED='isolated',
                      USERS='4',TARGET='playlists',MODE='B',RPS=str(rate),PLAYLIST_SORT=order)
        command=[k6,'run','--no-usage-report','-q','--out','json='+str(path),str(here.parent/'lab-baseline.js')]
        print(dt.datetime.now().isoformat(timespec='seconds'),rate,'RPS starting')
        start=time.monotonic()
        pending=0
        busy_since=None
        before=scrape(fetch,metrics)
        assert before['hikaricp_connections_max']==8
        def record(data):
            now=dt.datetime.now().astimezone().isoformat()
            save(out/'metrics.csv',dict(rps=rate,time=now,**data))
            cpu,memory=docker('exec',db,'sh','-c',
                'head -1 /sys/fs/cgroup/cpu.stat && cat /sys/fs/cgroup/memory.current').splitlines()
            sessions,active,locks,reads,hits=sql("""SELECT count(*),count(*) FILTER (WHERE state='active'),
                count(*) FILTER (WHERE wait_event_type='Lock'),
                (SELECT blks_read FROM pg_stat_database WHERE datname=current_database()),
                (SELECT blks_hit FROM pg_stat_database WHERE datname=current_database())
                FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()
                AND backend_type='client backend';""").split('|')
            save(out/'db.csv',dict(rps=rate,time=now,cpu_usec=cpu.split()[1],memory=memory,
                 sessions=sessions,active=active,lock_wait=locks,reads=reads,hits=hits))
        record(before)
        with sp.Popen(command,env=settings,stdout=sp.DEVNULL,stderr=sp.DEVNULL) as proc:
            try:
                while proc.poll() is None:
                    try:
                        proc.wait(timeout=2)
                    except sp.TimeoutExpired:
                        pass
                    data=scrape(fetch,metrics)
                    record(data)
                    pending=pending+1 if data['hikaricp_connections_pending'] else 0
                    if (data['system_cpu_usage'] or 0)>=0.8:
                        busy_since=busy_since or time.monotonic()
                    else:
                        busy_since=None
                    if (pending>=2 or data['hikaricp_connections_timeout_total']>before['hikaricp_connections_timeout_total']
                        or (busy_since and time.monotonic()-busy_since>=60) or time.monotonic()-start>95):
                        raise RuntimeError('Load stopped at resource threshold')
            finally:
                if proc.poll() is None:
                    proc.kill()
        measured=sql((here/'measure.sql').read_text())
        for line in measured.splitlines():
            save(out/'sql.csv',dict(rps=rate,**dict(zip(
                'kind calls total_exec_ms rows shared_hit shared_read'.split(),line.split('|')))))
        if not collect(path,out,rate) or proc.returncode:
            raise RuntimeError(('Stopped at stage',rate,proc.returncode))
        if compare:
            query=sql("""SELECT query FROM pg_stat_statements WHERE query ILIKE 'select % from playlists %order by%'
                          AND query NOT ILIKE '%pg_stat_statements%' AND calls=240;""")
            sort_key = 'subscriber_count' if order=='subscribeCount' else 'updated_at'
            assert sort_key+' desc' in query.split('order by ')[1] and 'playlist_subscriptions' not in query
            assert 'subscription_count|' not in measured
            (out/'page.sql').write_text(query+';\n')
        if i<len(steps):
            time.sleep(5)
    if compare:
        for step in sorted(folder.iterdir()):
            query=(step/'page.sql').read_text().replace('$1','21')
            (step/'plans.txt').write_text(sql('EXPLAIN (ANALYZE,BUFFERS) '+query)+'\n')
        return
    (out/'plans.txt').write_text(sql("""EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM playlists
        ORDER BY updated_at DESC,id ASC LIMIT 21;
        EXPLAIN (ANALYZE,BUFFERS) SELECT count(id) FROM playlists;""")+'\n')
