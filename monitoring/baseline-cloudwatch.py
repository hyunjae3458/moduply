"""Use the caller's active personal AWS profile, verify the lab account first."""
import argparse
import subprocess as sp,json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--window', choices=['first-day', 'A', 'B', 'B2'], default='first-day')
start, end = {
    'first-day': ('2026-12-18T01:49:00Z', '2026-12-18T15:00:00Z'),
    'B2': ('2026-12-19T03:42:00Z', '2026-12-19T03:48:00Z'),
    'B': ('2026-12-19T03:22:00Z', '2026-12-19T03:30:00Z'),
    'A': ('2026-12-19T02:15:00Z', '2026-12-19T02:21:00Z'),
}[parser.parse_args().window]

def run(*args):
 return sp.check_output(args,stderr=sp.DEVNULL,text=True).strip()
def aws(*args):
 try:return json.loads(run('aws','--region','ap-northeast-2',*args,'--output','json'))
 except sp.CalledProcessError as e:raise sp.CalledProcessError(e.returncode,args[:2]) from None
def tf(k):return run('terraform','-chdir=infra/terraform','output','-raw',k)
if aws('sts','get-caller-identity')['Account'] != tf('secret_arn').split(':')[4]:
    raise SystemExit("Unexpected AWS account")
db=tf('db_id')
ec=aws('ec2','describe-instances','--filters','Name=ip-address,Values='+tf('host'))['Reservations'][0]['Instances'][0]
print(ec['InstanceType'],aws('rds','describe-db-instances','--db-instance-identifier',db)['DBInstances'][0]['DBInstanceClass'])
for ns,key,val,metrics in [('RDS','DBInstanceIdentifier',db,'CPUUtilization DatabaseConnections ReadLatency WriteLatency ReadIOPS WriteIOPS CPUCreditBalance DiskQueueDepth'),('EC2','InstanceId',ec['InstanceId'],'CPUUtilization CPUCreditBalance')]:
 for m in metrics.split():
  rows=aws('cloudwatch','get-metric-statistics','--namespace','AWS/'+ns,'--metric-name',m,'--dimensions','Name='+key+',Value='+val,'--start-time',start,'--end-time',end,'--period',('300' if ns=='EC2' or 'Credit' in m else '60'),'--statistics','Average')['Datapoints']
  xs=[r['Average'] for r in rows]
  if xs:print(ns,m,len(xs),*[round(z,7) for z in (min(xs),sum(xs)/len(xs),max(xs))],max(rows,key=lambda r:r['Average'])['Timestamp'])
  else:print(m,'NA')
