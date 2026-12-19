"""Recheck raw metrics from run.py --playlist-b. Print Markdown for completed steps."""
import csv
import datetime as dt
import json
from pathlib import Path
import sys

from experiment import stats


def report(folder):
    def load(name):
        with (folder / (name+'.csv')).open(newline='') as f:
            return list(csv.DictReader(f))

    summary, reads, metrics, db, sql = map(load, ['summary','reads','metrics','db','sql'])
    tables = [[],[],[],[]]
    for row in summary:
        r = row['rps']
        def step(data):
            return [x for x in data if x['rps']==r]
        samples, m, d = map(step, [reads, metrics, db])
        q = {x['kind']:x for x in step(sql)}
        n = int(r)*60
        assert n==len(samples)==int(row['success'])
        assert json.loads(row['statuses'])=={'200':n+4}
        assert not float(row['errors']) and not float(row['dropped'])
        assert all(x['status']=='200' for x in samples)
        assert stats([float(x['ms']) for x in samples])==[float(row[k]) for k in ('mean','p50','p95','p99','max')]
        def delta(k, data=m):
            return float(data[-1][k])-float(data[0][k])
        def peak(k, data=m):
            return max(float(x[k]) for x in data)
        def avg(k):
            return sum(float(x[k]) for x in m[1:])/(len(m)-1)
        def elapsed(a,b):
            return (dt.datetime.fromisoformat(b)-dt.datetime.fromisoformat(a)).total_seconds()
        def clock(x):
            return dt.datetime.fromisoformat(x).astimezone(dt.timezone(dt.timedelta(hours=9))).strftime('%H:%M:%S')
        span=elapsed(samples[0]['completed'],samples[-1]['completed'])
        assert abs(span-(n-1)/int(r))<1 and len(m)==len(d)>20
        assert max(elapsed(a['time'],b['time']) for a,b in zip(m,m[1:]))<5
        h='hikaricp_connections_'
        def duration(key):
            return round(delta(key+'_sum')*1000/delta(key+'_count'),3)
        assert delta('http_server_requests_seconds_count')==n
        assert delta(h+'timeout_total')==0 and peak(h+'max')==8
        assert int(q['auth']['calls'])==n+4
        keys='page total contents links owner subscriptions subscription_count'.split()
        if 'subscription_count' not in q:  # Older runs included a separate GROUP BY.
            keys.remove('subscription_count')
        assert all(int(q[k]['calls'])==n for k in keys)
        assert int(q['links']['rows'])==n*100
        def cost(k):
            return float(q[k]['total_exec_ms'])/n
        window=clock(samples[0]['completed'])+'~'+clock(samples[-1]['completed'])
        # k6 emits read_success_ms after decoding. These are approximate intervals.
        events=[]
        for sample in samples:
            end=dt.datetime.fromisoformat(sample['completed']).timestamp()
            events.extend([(end-float(sample['ms'])/1000,1),(end,-1)])
        concurrent=maximum=0
        for _, change in sorted(events):
            concurrent+=change
            maximum=max(maximum,concurrent)
        tables[0].append([r, window, n,maximum,*[row[k] for k in ('mean','p50','p95','p99','max','login_ms')]])
        tables[1].append([r,duration('http_server_requests_seconds'),duration(h+'acquire_seconds'),
            duration(h+'usage_seconds'),int(peak(h+'active')),int(peak(h+'idle')),int(peak(h+'pending')),
            int(delta(h+'usage_seconds_count'))])
        tables[2].append([r,round(100*avg('process_cpu_usage'),2),round(100*avg('system_cpu_usage'),2),
            round(peak('jvm_memory_used_bytes')/2**20,1),int(delta('jvm_gc_pause_seconds_count')),
            round(1000*delta('jvm_gc_pause_seconds_sum')),
            round(delta('cpu_usec',d)/1e6/elapsed(d[0]['time'],d[-1]['time']),2),
            int(peak('sessions',d)),int(peak('lock_wait',d))])
        tables[3].append([r,*[round(cost(k),3) for k in ('page','total','links','contents')],
            round(sum(cost(k) for k in keys),3),sum(int(q[k]['shared_read']) for k in keys)])
    headers=['RPS|KST|성공|최대 중첩 추정|평균|p50|p95|p99|최대|로그인 평균',
             'RPS|서버 평균|획득 평균|점유 평균|active 최대|idle 최대|pending 최대|대여 횟수',
             'RPS|앱 CPU %|호스트 CPU %|힙 최대 MiB|GC 횟수|GC 합계 ms|DB CPU 코어|연결 최대|잠금 대기 최대',
             'RPS|목록|전체 건수|연결|콘텐츠|SQL 합계|shared read 합계']
    for header,rows in zip(headers,tables):
        print('\n|'+header+'|')
        print('|'+'---|'*(header.count('|')+1))
        for values in rows:
            print('|'+'|'.join(map(str,values))+'|')


if __name__=='__main__':
    report(Path(sys.argv[1]))
