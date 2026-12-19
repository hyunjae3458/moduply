"""Read-only Prometheus snapshot. Pass two ISO timestamps with offsets."""
import sys, datetime as dt, collections as c
sys.dont_write_bytecode = True
import hourly

hourly.BASE = 'http://127.0.0.1:19090/api/v1/query'
a,b = [dt.datetime.fromisoformat(x).timestamp() for x in sys.argv[1:]]
w = str(int(b-a))+'s'
def query(s):
    return hourly.query(s.replace('[W:', '['+w+':').replace('[W]', '['+w+']'),b)
def time(t):
    return dt.datetime.fromtimestamp(t,hourly.KST).strftime('%H:%M:%S')
for r in query('up[W]'):
    ts=[t for t,v in r['values'] if v=='1']
    if ts:
        print(r['metric']['job'],time(ts[0]),time(ts[-1]),len(ts),max(y-x for x,y in zip([a]+ts,ts+[b])))
# Only valid for a process started within this observation window.
starts = query('process_start_time_seconds{job="moduply"}')
if len(starts)!=1 or float(starts[0]['value'][1]) < a:
    sys.exit('Expected a fresh process. Use hourly.py for ongoing windows.')
start=float(starts[0]['value'][1])
print('process',time(start))
counts=c.Counter()
bins=c.Counter()
for row in query('http_server_requests_seconds_count{job="moduply",uri=~"/api/.*"}[W]'):
    m=row['metric']
    for t,n in hourly.increments([(t,v) for t,v in row['values'] if t>=start],start):
        if n:
            counts[m['method'],m['uri'],m['status']]+=n
            bins[t]+=n
print(sum(counts.values()),len(bins),[(time(t),n) for t,n in bins.most_common(3)])
for k,n in counts.most_common():
    if n>=10 or k[2][0]!='2': print(*k,n)
print('non-route',[(r['metric'],r['value'][1]) for r in query('sum by(uri,status)(http_server_requests_seconds_count{status=~"4..|5..",uri!~"/api/.*"})')][:20])
sel='{job="moduply",method="GET",status="200",uri=~"/api/contents|/api/playlists|/api/notifications|/api/contents/.*|/api/conversations"}'
for q in [.5,.95,.99]:
    print(q,{r['metric']['uri']:round(float(r['value'][1]),2) for r in query(f'1000*histogram_quantile({q},sum by(uri,le)(http_server_requests_seconds_bucket{sel}))')})
for expr in ['sum by(uri)(http_server_requests_seconds_sum@)*1000/sum by(uri)(http_server_requests_seconds_count@)','max by(uri)(max_over_time(http_server_requests_seconds_max@[W]))*1000','changes(process_start_time_seconds{job="moduply"}[W])','max_over_time(hikaricp_connections_active[W])','min_over_time(hikaricp_connections_idle[W])','max_over_time(hikaricp_connections_pending[W])','max_over_time(hikaricp_connections_max[W])','increase(hikaricp_connections_timeout_total[W])','max_over_time(process_cpu_usage[W])','100*(1-avg(rate(node_cpu_seconds_total{mode="idle"}[W])))','100*(1-min_over_time(node_memory_MemAvailable_bytes[W])/node_memory_MemTotal_bytes)','max_over_time((sum(jvm_memory_used_bytes{area="heap"}))[W:30s])/1048576','sum(increase(jvm_gc_pause_seconds_count[W]))','sum(increase(jvm_gc_pause_seconds_sum[W]))','max_over_time(tomcat_threads_busy_threads[W])']:
    print(expr,[(r['metric'].get('uri',''),round(float(r['value'][1]),4)) for r in query(expr.replace('@',sel))])
for x in ['acquire','usage']:
    p='hikaricp_connections_'+x+'_seconds_'
    for expr in [f'1000*increase({p}sum[W])/increase({p}count[W])',f'1000*histogram_quantile(.95,rate({p}bucket[W]))',f'1000*max_over_time({p}max[W])']:
        print(x, [round(float(r['value'][1]),4) for r in query(expr)])
