"""Offline validation of scenario D and per-request SQL accounting."""
import csv
import datetime as dt
from pathlib import Path
import sys

from experiment import stats


def verify(folder):
    def rows(name):
        with (folder / (name+'.csv')).open(newline='') as file:
            return list(csv.DictReader(file))

    reads, summary, sql = map(rows, ('reads', 'summary', 'sql'))
    assert len(reads) == 360
    assert [s['stage'] for s in summary] == ['base','full','medium','large','dense','repeat']
    print('stage first_KST last_KST page_ms count_ms links_ms content_ms other_ms total_sql_ms shared_reads')
    for s in summary:
        stage = s['stage']
        subset = [r for r in reads if r['stage']==stage]
        assert len(subset)==60 and all(r['status']=='200' for r in subset)
        assert all((r['links'],r['playlists'])==(s['links'],s['playlists']) for r in subset)
        assert stats([float(r['ms']) for r in subset]) == [
            float(s[key]) for key in ('mean_ms','p50','p95','p99','max')]
        assert round(sum(int(r['bytes']) for r in subset)/60,1)==float(s['bytes'])
        assert float(s['server_count'])==60
        q = {r['kind']:r for r in sql if r['stage']==stage}
        categories = ['page','total','links','contents','owner','subscription_count','subscriptions']
        if 'subscription_count' not in q:  # Older runs included a separate GROUP BY.
            categories.remove('subscription_count')
        assert all(int(q[k]['calls'])==60 for k in categories)
        assert int(q['auth']['calls'])==64
        assert int(q['links']['rows'])==60*int(s['links'])
        assert int(q['contents']['rows'])==60*min(int(s['links']),145)
        costs = [float(q[k]['total_exec_ms'])/60 for k in categories]
        times = [dt.datetime.fromisoformat(r['completed']).astimezone(
            dt.timezone(dt.timedelta(hours=9))).strftime('%H:%M:%S') for r in (subset[0],subset[-1])]
        print(stage, *times, *(round(x,3) for x in [*costs[:4],sum(costs[4:]),sum(costs)]),
              sum(int(q[k]['shared_read']) for k in categories))


if __name__=='__main__':
    verify(Path(sys.argv[1]))
