"""Read one completed KST hour from the existing local Prometheus tunnel."""
import argparse
import collections
import datetime as dt
import json
import math
import urllib.parse
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
BASE = 'http://127.0.0.1:9090/api/v1/query'


def query(expr, end):
    url = BASE + '?' + urllib.parse.urlencode({'query': expr, 'time': end})
    with urllib.request.urlopen(url, timeout=12) as response:
        body = json.load(response)
    if body.get('status') != 'success' or body.get('warnings'):
        raise RuntimeError('Prometheus query failed or incomplete')
    return body['data']['result']


def increments(samples, start):
    # Use a pre-window sample. A new label set can start at 1, which
    # increase() can miss. Only count it if scrape continuity is known.
    prev = None
    for t, value in samples:
        current = int(float(value))
        if t > start:
            yield t, current if prev is None or current < prev else current - prev
        prev = current


def finite(rows):
    if not rows or not math.isfinite(float(rows[0]['value'][1])):
        return 'N/A'
    return round(float(rows[0]['value'][1]), 2)


def report(end):
    start = end - 3600
    local = lambda t: dt.datetime.fromtimestamp(t, KST).isoformat(timespec='minutes')
    print(local(start), '→', local(end), '(KST) | all callers, by scrape time')
    up = query('up{job=~"moduply|host"}[3645s]', end)
    if not any(row['metric']['job'] == 'moduply' for row in up):
        raise RuntimeError('No app scrape data in this window')
    for row in up:
        samples = row['values']
        times = [t for t, v in samples if v == '1']
        gaps = [b-a for a, b in zip(times, times[1:])]
        if not times or times[0] > start or end-times[-1] > 25 or max(gaps, default=0) > 25:
            raise RuntimeError('Incomplete scrape coverage: ' + row['metric']['job'])
    if not any(row['metric']['job'] == 'host' for row in up):
        print('Host scrape missing')
    starts = query('process_start_time_seconds{job="moduply"}[3645s]', end)
    if len(starts) != 1 or len({v for _, v in starts[0]['values']}) != 1:
        raise RuntimeError('Missing or changed app process. Split the observation window.')
    unknown = collections.Counter()
    outcomes = collections.Counter()
    counts = collections.defaultdict(collections.Counter)
    minutes = collections.Counter()
    for row in query('http_server_requests_seconds_count{job="moduply",uri=~"/api/.*|UNKNOWN"}[3645s]', end):
        m = row['metric']
        for t, n in increments(row['values'], start):
            if n:
                if m['uri'] == 'UNKNOWN':
                    unknown[m['method'], m['status']] += n
                    continue
                outcomes[m['status']] += n
                counts[m['method'], m['uri']][m['status']] += n
                minutes[local(t)] += n
    total = sum(minutes.values())
    print('API', total, 'active minutes', len(minutes), 'top minutes', minutes.most_common(3))
    print('API by status', dict(outcomes))
    print('UNKNOWN outside API total', dict(unknown))
    print('Requests | share | status | method and route')
    for (verb, uri), statuses in sorted(counts.items(), key=lambda x: -sum(x[1].values())):
        n = sum(statuses.values())
        print(n, f'{100*n/total:.1f}%', dict(statuses), verb, uri)
    for group, match in [
        ('API success', 'uri=~"/api/.*",uri!="/api/sse",status=~"2.."'),
        ('API errors', 'uri=~"/api/.*",uri!="/api/sse",status=~"[45].."'),
        ('SSE duration', 'uri="/api/sse",status=~"2.."'),
    ]:
        selector = '{job="moduply",' + match + '}'
        avg = ('1000 * sum(rate(http_server_requests_seconds_sum' + selector + '[1h]))'
               ' / sum(rate(http_server_requests_seconds_count' + selector + '[1h]))')
        print(group, 'mean ms', finite(query(avg, end)))
        if group == 'SSE duration':
            continue  # long streams exceed the HTTP histogram range
        for q in (0.50, 0.95, 0.99):
            expr = (f'1000 * histogram_quantile({q},sum by (le) (rate('
                    f'http_server_requests_seconds_bucket{selector}[1h])))')
            print(group, f'p{int(q*100)} ms (estimate)', finite(query(expr, end)))
    for q in (0.50, 0.95, 0.99):
        expr = ('1000 * histogram_quantile(' + str(q) + ',sum by (uri,le) (rate('
                'http_server_requests_seconds_bucket{job="moduply",method="GET",status="200",'
                'uri=~"/api/contents|/api/playlists|/api/conversations"}[1h])))')
        values = {r['metric']['uri']: round(float(r['value'][1]), 2)
                  for r in query(expr, end) if math.isfinite(float(r['value'][1]))}
        print('GET 200 p' + str(int(q*100)) + ' ms (histogram estimate)', values or 'N/A')
    for expr in ['max_over_time(hikaricp_connections_pending{job="moduply"}[1h])',
                 'increase(hikaricp_connections_timeout_total{job="moduply"}[1h])',
                 'changes(process_start_time_seconds{job="moduply"}[1h])']:
        print(expr, [r['value'][1] for r in query(expr, end)] or 'N/A')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--end', help='KST YYYY-MM-DDTHH:00, defaults to last full hour')
    parser.add_argument('--port', type=int, default=9090)
    args = parser.parse_args()
    BASE = f'http://127.0.0.1:{args.port}/api/v1/query'
    arg = args.end
    now = dt.datetime.now(KST)
    end = (dt.datetime.strptime(arg, '%Y-%m-%dT%H:00').replace(tzinfo=KST)
           if arg else now.replace(minute=0, second=0, microsecond=0))
    if end > now:
        parser.error('Window not complete')
    report(int(end.timestamp()))
