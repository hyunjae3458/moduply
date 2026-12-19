"""Compare k6 A or B plateaus with the surrounding single-instance lab scrapes."""
import argparse
import collections
import csv
import datetime as dt
import json
import math
import statistics
from pathlib import Path

import hourly


def percentile(values, p):
    ordered = sorted(values)
    position = (len(ordered) - 1) * p
    i = int(position)
    return ordered[i] + (position - i) * (ordered[math.ceil(position)] - ordered[i])


def stats(name, values):
    if values:
        numbers = [statistics.mean(values), *[percentile(values, p) for p in (.5, .95, .99)],
                   max(values)]
        print(name, len(values), 'mean/p50/p95/p99/max', *[round(n, 3) for n in numbers])


def read_points(path):
    metrics = collections.defaultdict(list)
    timestamps = []
    statuses = collections.Counter()
    routes = set()
    with path.open() as lines:
        for row in map(json.loads, lines):
            if row['type'] != 'Point':
                continue
            name, data = row['metric'], row['data']
            tags = data.get('tags') or {}
            if tags.get('phase') == 'auth' and name != 'login_ms':
                continue
            if name == 'read_requests':
                timestamps.append(dt.datetime.fromisoformat(data['time']).timestamp())
                routes.add(tags['route'])
                statuses[tags['status']] += 1
            metrics[name].append(data['value'])
    if len(routes) != 1 or not routes.issubset({'contents', 'playlists', 'conversations'}):
        raise ValueError('Expected one A/B list route per file')
    print(next(iter(routes)), 'status', dict(statuses),
          'dropped', sum(metrics['dropped_iterations']))
    for name in ('login_ms', 'read_success_ms', 'read_failure_ms', 'response_body_bytes',
                 'page_items', 'playlist_content_items', 'http_req_waiting', 'http_req_receiving'):
        stats(name, metrics[name])
    return next(iter(routes)), min(timestamps), max(timestamps)


def local(t):
    return dt.datetime.fromtimestamp(t, hourly.KST).isoformat(timespec='milliseconds')


def csv_windows(path):
    """Recheck public, de-identified successful A/B observations without k6 logs."""
    with path.open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError('Empty CSV')
    stage_b = 'target_rps' in rows[0]
    rates = (10, 20, 30) if rows[0].get('target_rps') == '10' else (1, 2, 4, 8)
    stages = ([('playlists', rate) for rate in rates] if stage_b
              else [(route, 1) for route in ('contents', 'playlists', 'conversations')])
    if len(rows) != sum(rate * 60 for _, rate in stages):
        raise ValueError('Incomplete archived run')
    for route, rate in stages:
        samples = [row for row in rows if row['route'] == route
                   and int(row.get('target_rps', 1)) == rate]
        if len(samples) != 60 * rate or any(row['status'] != '200' for row in samples):
            raise ValueError('Unexpected sample count or response status')
        timestamps = [dt.datetime.fromisoformat(row['completed_kst']).timestamp()
                      for row in samples]
        print(route, 'target RPS', rate, 'GET 200', len(samples))
        for name in ('read_success_ms', 'http_req_waiting', 'http_req_receiving',
                     'response_body_bytes', 'page_items', 'playlist_content_items'):
            stats(name, [float(row[name]) for row in samples if row[name]])
        events = []
        for end, row in zip(timestamps, samples):
            start = end - float(row['read_success_ms']) / 1000
            events.extend([(start, 1), (end, -1)])
        active = peak = 0
        overlap = 0.0
        previous = min(events)[0]
        for when, change in sorted(events):
            if active >= 2:
                overlap += when - previous
            previous = when
            active += change
            peak = max(peak, active)
        print('estimated overlapping k6 HTTP durations, peak', peak,
              'seconds with 2 or more', round(overlap, 3))
        yield route, min(timestamps), max(timestamps)


def compare(route, first, last):
    # Include a scrape before the first request and the first scrape after the last.
    end = last + 25
    duration = math.ceil(end - first) + 35

    def series(selector):
        return hourly.query(f'{selector}[{duration}s]', end)

    up = series('up{job="moduply"}')
    if len(up) != 1:
        raise RuntimeError('Expected a single lab app')
    times = [t for t, value in up[0]['values'] if value == '1']
    left = max(t for t in times if t < first - 1)
    right = min(t for t in times if t > last)
    points = [t for t in times if left <= t <= right]
    if max(b - a for a, b in zip(points, points[1:])) > 25:
        raise RuntimeError('Incomplete coverage')
    print('KST read completions', local(first), local(last), 'scrapes', local(left), local(right))
    selector = '{job="moduply",method="GET",status="200",uri="/api/' + route + '"}'
    prefix = 'http_server_requests_seconds_'

    def delta(metric):
        total = 0
        for row in series(metric):
            vals = {t: float(v) for t, v in row['values']}
            total += vals[right] - vals.get(left, 0)
        return total

    count = delta(prefix + 'count' + selector)
    seconds = delta(prefix + 'sum' + selector)
    all_api = delta(prefix + 'count{job="moduply",uri=~"/api/.*"}')
    print('API total', all_api, 'GET 200', count, 'server mean ms',
          round(1000 * seconds / count, 3) if count else 'N/A')
    buckets = collections.Counter()
    for row in series(prefix + 'bucket' + selector):
        vals = {t: float(v) for t, v in row['values']}
        buckets[float(row['metric']['le'])] += vals[right] - vals.get(left, 0)
    if not count or buckets[math.inf] != count:
        raise RuntimeError('Missing or inconsistent histogram')
    for quantile in (0.50, 0.95, 0.99):
        lower, before = 0., 0.
        rank = count * quantile
        for upper, n in sorted(buckets.items()):
            if n >= rank:
                estimate = lower + (upper - lower) * (rank - before) / (n - before)
                print('server p' + str(round(quantile * 100)), 'ms',
                      round(1000 * estimate, 3) if math.isfinite(upper) else 'above last bucket')
                break
            lower, before = upper, n
    maxima = [float(value) for row in series(prefix + 'max' + selector)
              for t, value in row['values'] if left < t <= right]
    if maxima:
        print('rolling max ms', round(1000 * max(maxima), 3))
    for kind in ('acquire', 'usage'):
        metric = 'hikaricp_connections_' + kind + '_seconds_'
        n = delta(metric + 'count{job="moduply"}')
        total = delta(metric + 'sum{job="moduply"}')
        print(kind, n, 'pool mean ms', round(1000 * total / n, 3) if n else 'N/A')
    for metric in ('jvm_gc_pause_seconds_count', 'jvm_gc_pause_seconds_sum',
                   'hikaricp_connections_timeout_total'):
        print(metric, round(delta(metric + '{job="moduply"}'), 5))
    for metric in ('hikaricp_connections_active', 'hikaricp_connections_idle',
                   'hikaricp_connections_pending', 'hikaricp_connections_max', 'process_cpu_usage'):
        values = [float(v) for row in series(metric + '{job="moduply"}')
                  for t, v in row['values'] if left < t <= right]
        if values:
            print(metric, 'min/max', round(min(values), 4), round(max(values), 4))
    for expr in ('100*(1-avg(rate(node_cpu_seconds_total{mode="idle",job="host"}[W])))',
                 '100*(1-node_memory_MemAvailable_bytes/node_memory_MemTotal_bytes)',
                 'sum(jvm_memory_used_bytes{area="heap",job="moduply"})/1048576'):
        result = hourly.query(expr.replace('[W]', f'[{round(right-left)}s]'), right)
        print(expr, [round(float(row['value'][1]), 3) for row in result])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--port', type=int, default=19090)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    hourly.BASE = f'http://127.0.0.1:{args.port}/api/v1/query'
    for path in args.files:
        windows = csv_windows(path) if path.suffix == '.csv' else [read_points(path)]
        for window in windows:
            if not args.offline:
                compare(*window)
