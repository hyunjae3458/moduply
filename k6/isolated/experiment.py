"""Measurement helpers for the disposable playlist experiment."""
import collections
import csv
import datetime as dt
import json
import statistics
import subprocess as sp
import urllib.parse
import urllib.request
from pathlib import Path

here = Path(__file__).resolve().parent


def prepare(sql, label):
    if sql("select current_database();") != "playlist_fixture":
        raise RuntimeError("Fixture required")
    changes = {
        'base': '',
        'full': (here/'grow.sql').read_text(),
        'medium': 'SELECT add_lists(71,7000);',
        'large': 'SELECT add_lists(7001,70000);',
        'dense': (here/'dense.sql').read_text(),
        'repeat': """DELETE FROM playlist_contents WHERE id IN
                     (SELECT fixture_id('r',100*i+j) FROM generate_series(1,20) i
                      CROSS JOIN generate_series(6,50) j);""",
    }
    sql(changes[label] + """
        VACUUM ANALYZE playlists;
        VACUUM ANALYZE playlist_contents;
        VACUUM ANALYZE playlist_subscriptions;
        ANALYZE contents;
        ANALYZE users;""")


def warm(web, auth, size, links, order='updatedAt'):
    base = f'http://127.0.0.1:{web}/api/'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = urllib.parse.urlencode({'username': auth['LAB_EMAIL_1'],
                                   'password': auth['LAB_PASSWORD']}).encode()
    with opener.open(base+'auth/sign-in', body, timeout=10) as response:
        token = json.load(response)['accessToken']
    req = urllib.request.Request(base+f'playlists?limit=20&sortBy={order}&sortDirection=DESCENDING',
                                 headers={'Authorization':'Bearer '+token})
    for _ in range(15):
        with opener.open(req, timeout=10) as response:
            page = json.load(response)
        assert page['sortBy']==order
        if order=='subscribeCount':
            assert [row['subscriberCount'] for row in page['data']]==[2,2]+[1]*18
        assert page['totalCount']==size and len(page['data'])==min(20,size)
        assert sum(len(row['contents']) for row in page['data'])==links


def snapshot(fetch, port):
    result = collections.Counter()
    for line in fetch(port, '/actuator/prometheus').splitlines():
        name = line.split('{',1)[0].split(' ')[0]
        if name.startswith('http_server_requests_seconds_'):
            if 'uri="/api/playlists"' not in line or 'status="200"' not in line:
                continue
        elif not name.startswith(('hikaricp_', 'jvm_gc_pause_seconds_', 'process_cpu_usage')):
            continue
        if name.endswith('_bucket'):
            continue
        result[name] += float(line.split()[-1])
    return result


def stats(values):
    p = statistics.quantiles(values,n=100,method='inclusive')
    return [round(v,3) for v in (statistics.mean(values),statistics.median(values),p[94],p[98],max(values))]


def measure(tmp, web, auth, k6, env, label, size, links, out):
    path = tmp/(label+'.json')
    settings = dict(env, **auth, BASE_URL=f'http://127.0.0.1:{web}', APPROVED='isolated',
                    USERS='4', TARGET='playlists', MODE='D', RPS='1')
    cmd=[k6,'run','--no-usage-report','-q','--out','json='+str(path),str(here.parent/'lab-baseline.js')]
    result=sp.run(cmd, env=settings, capture_output=True, text=True, timeout=110)
    points=collections.defaultdict(list)
    if path.exists():
        for row in map(json.loads,path.open()):
            if row['type']=='Point':
                points[row['metric']].append(row['data'])
    def values(metric):
        return [r['value'] for r in points[metric]]
    statuses=collections.Counter(r['tags']['status'] for r in points['http_reqs'])
    if result.returncode or statuses!={'200':64} or sum(values('dropped_iterations')):
        raise RuntimeError((label,result.returncode,dict(statuses),len(values('read_success_ms'))))
    assert len(values('read_success_ms'))==60
    assert set(values('page_items'))=={min(20,size)} and set(values('playlist_content_items'))=={links}
    with (out/'reads.csv').open('a', newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        if not f.tell():
            writer.writerow(['stage','playlists','links','completed','status','ms','bytes'])
        assert len(values('response_body_bytes'))==60
        for point,amount in zip(points['read_success_ms'], values('response_body_bytes')):
            writer.writerow([label,size,links,point['time'],point['tags']['status'],point['value'],amount])
    return stats(values('read_success_ms'))+[round(statistics.mean(values('response_body_bytes')),1),
                                            round(statistics.mean(values('login_ms')),3)]


def experiment(tmp,web,metrics,auth,*,sql,fetch,k6,env,out):
    out.mkdir(parents=True,exist_ok=False)
    print('Results',out.name)
    for label,size,links in [('base',7,37),('full',70,100),('medium',7000,100),
                             ('large',70000,100),('dense',70000,1000),('repeat',70000,100)]:
        prepare(sql,label)
        warm(web,auth,size,links)
        sql('SELECT pg_stat_statements_reset();')
        before=snapshot(fetch,metrics)
        print(dt.datetime.now().isoformat(timespec='seconds'),label,size,links,'starting')
        data=measure(tmp,web,auth,k6,env,label,size,links,out)
        after=snapshot(fetch,metrics)
        counters={k:after[k]-before[k] for k in after}
        def mean_ms(prefix):
            count=counters.get(prefix+'_count',0)
            return round(counters[prefix+'_sum']*1000/count,3) if count else None
        data += [mean_ms(k) for k in ['http_server_requests_seconds','hikaricp_connections_acquire_seconds',
                                      'hikaricp_connections_usage_seconds']]
        data += [counters.get('http_server_requests_seconds_count'),counters.get('hikaricp_connections_usage_seconds_count'),
                 counters.get('hikaricp_connections_timeout_total'),counters.get('jvm_gc_pause_seconds_count'),
                 round(1000*counters.get('jvm_gc_pause_seconds_sum',0),3)]
        with (out/'summary.csv').open('a',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            if not f.tell():
                writer.writerow('stage playlists links mean_ms p50 p95 p99 max bytes login_ms server_ms acquire_ms usage_ms server_count borrows timeouts gc_count gc_ms'.split())
            writer.writerow([label,size,links,*data])
        print(label,'summary',data)
        measured=sql((here/'measure.sql').read_text())
        with (out/'sql.csv').open('a',newline='') as f:
            writer=csv.writer(f,lineterminator='\n')
            if not f.tell():
                writer.writerow('stage kind calls total_exec_ms rows shared_hit shared_read'.split())
            for line in measured.splitlines():
                writer.writerow([label,*line.split('|')])
        print(measured)
        plans=sql("""EXPLAIN (ANALYZE,BUFFERS) SELECT * FROM playlists ORDER BY updated_at DESC,id ASC LIMIT 21;
                     EXPLAIN (ANALYZE,BUFFERS) SELECT count(id) FROM playlists;""")
        (out/(label+'.txt')).write_text(plans+'\n')
