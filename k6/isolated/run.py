"""macOS, local Docker Desktop, Java 17 and k6. No remote target option."""
import socketserver
import threading
import collections
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess as sp
import tempfile
import time
import urllib.request
import zipfile

here = Path(__file__).resolve().parent
root = here.parents[1]
prefix = 'playlist-d-' + secrets.token_hex(5)
db, cache = prefix+'-pg', prefix+'-redis'
created = []
bridges = []
password = secrets.token_hex(24)
app = None
out = root/'k6/reports/lab'/dt.datetime.now().strftime('%Y%m%d-%H%M%S-D')
env = {'PATH': os.environ['PATH'], 'HOME':os.environ['HOME']}
os.umask(0o077)


def docker(*args, stdin=None):
    result = sp.run(['docker','--context','desktop-linux',*args], text=True, input=stdin,
                    capture_output=True, env=dict(env, POSTGRES_PASSWORD=password))
    if result.returncode:
        # Never forward raw database errors, connection strings or application logs.
        message = re.findall(r'ERROR:  ([a-zA-Z ]+)|Error response from daemon: ([a-zA-Z ]+)', result.stderr)
        raise RuntimeError((args[0], message[:2], result.returncode))
    return result.stdout.strip()


def sql(statement):
    return docker('exec','-i',db,'psql','-X','-Atq','-v','ON_ERROR_STOP=1','-U','postgres',
                  '-d','playlist_fixture',stdin=statement)


class LocalBridge(socketserver.ThreadingTCPServer):
    daemon_threads = True


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        # One full-duplex stream per pooled connection. Neither service publishes ports.
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        addr = self.server.destination
        command = f'exec 3<>/dev/tcp/127.0.0.1/{addr}; cat <&3 & cat >&3; kill $! 2>/dev/null'
        with sp.Popen(['docker','--context','desktop-linux','exec','-i',self.server.cid,
                       'bash','-ec',command],stdin=self.request,stdout=self.request,
                      stderr=sp.DEVNULL,env=env) as proc:
            proc.wait()


def container(name, port, image, opts, cmd):
    cid = docker('run','--pull=never','-d','--name',name,'--network',prefix,
                 *opts,image,*cmd)
    created.append(cid)
    assert docker('port',cid)==''
    server = LocalBridge(('127.0.0.1',0), Relay)
    server.cid,server.destination = cid,port
    bridges.append(server)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server.server_address[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]


def local_get(port, path, data=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(f'http://127.0.0.1:{port}'+path,
                                 data=json.dumps(data).encode() if data else None,
                                 headers={'Content-Type':'application/json'})
    with opener.open(req,timeout=5) as res:
        return res.read().decode()


def initialize(tmp):
    global app
    pg = container(db,5432,'postgres:18.6-bookworm',
                   ['-e','POSTGRES_PASSWORD','-e','POSTGRES_DB=playlist_fixture',
                    '--tmpfs','/var/lib/postgresql:rw,size=1024m'],
                   ['postgres','-c','shared_preload_libraries=pg_stat_statements',
                    '-c','log_min_error_statement=panic'])
    redis = container(cache,6379,'redis:8',['--tmpfs','/data:rw,size=64m'],
                      ['redis-server','--save','','--appendonly','no'])
    for _ in range(60):
        if 'accepting connections' in docker('exec',db,'sh','-c',
                'pg_isready -h 127.0.0.1 -U postgres -d playlist_fixture || true'):
            break
        time.sleep(1)
    print('PostgreSQL',sql('SHOW server_version;'),'Redis',docker('exec',cache,'redis-server','--version').split()[2])
    with zipfile.ZipFile(jar) as bundle:
        core, = [p for p in bundle.namelist() if p.startswith('BOOT-INF/lib/spring-batch-core-')]
        with zipfile.ZipFile(io.BytesIO(bundle.read(core))) as batch:
            schema = batch.read('org/springframework/batch/core/schema-postgresql.sql').decode()
    sql('CREATE EXTENSION pg_stat_statements;\n'+(root/'src/main/resources/schema.sql').read_text()+'\n'+schema)
    web, metrics = free_port(), free_port()
    assert len({web,metrics,pg,redis})==4
    with socket.create_connection(('127.0.0.1',redis),timeout=5) as sock:
        sock.sendall(b'PING\r\n')
        assert sock.recv(128).startswith(b'+PONG')
    settings = dict(PATH=env['PATH'],HOME=str(tmp),SPRING_PROFILES_ACTIVE='prod,lab',
        SERVER_ADDRESS='127.0.0.1',SERVER_PORT=str(web),MANAGEMENT_SERVER_ADDRESS='127.0.0.1',
        MANAGEMENT_SERVER_PORT=str(metrics),RDS_URL=f'jdbc:postgresql://127.0.0.1:{pg}/playlist_fixture',
        RDS_USERNAME='postgres',RDS_PASSWORD=password,REDIS_HOST='127.0.0.1',REDIS_PORT=str(redis),
        MODUPLY_EVENT_TYPE='spring',BINARY_CONTENT_STORAGE_TYPE='local',LOCAL_STORAGE_ROOT_PATH=str(tmp/'uploads'),
        CONTENT_IMPORT_BATCH_ENABLED='false',CONTENT_IMPORT_BATCH_INITIAL_IMPORT_ENABLED='false',
        JWT_SECRET_KEY=secrets.token_hex(64),ADMIN_EMAIL='system@fixture.invalid',ADMIN_PASSWORD=secrets.token_hex(18),
        CORS_ALLOWED_ORIGINS=f'http://127.0.0.1:{web}',SPRING_MAIL_HOST='127.0.0.1',
        OAUTH_SUCCESS_URL='http://127.0.0.1/',OAUTH_FAILURE_URL='http://127.0.0.1/')
    for key in 'GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET KAKAO_CLIENT_ID KAKAO_CLIENT_SECRET SMTP_USERNAME SMTP_PASSWORD AWS_S3_ACCESS_KEY AWS_S3_SECRET_KEY AWS_S3_REGION AWS_S3_BUCKET TMDB_READ_ACCESS_TOKEN SPORTS_DB_API_KEY'.split():
        settings[key]='unused'
    policy = '(version 1)(allow default)(deny network-outbound)' + ''.join(
        f'(allow network-outbound (remote ip "localhost:{p}"))' for p in (pg,redis))
    app = sp.Popen(['sandbox-exec','-p',policy,'java','-Xms128m','-Xmx384m','-XX:MaxMetaspaceSize=256m',
                    '-XX:+UseSerialGC','-jar',str(jar)],cwd=tmp,env=settings,
                   stdout=sp.PIPE,stderr=sp.STDOUT)
    errors = collections.deque(maxlen=15)
    def drain():
        for line in app.stdout:
            s=line.decode(errors='replace')
            errors.extend(re.findall(r'\b\w+(?:Exception|Error)\b|sandbox-exec: [A-Za-z ]+|Operation not permitted|Connection refused|Could not resolve placeholder .[A-Z_]+',s))
    threading.Thread(target=drain,daemon=True).start()
    for _ in range(100):
        if app.poll() is not None:
            time.sleep(.8)
            raise RuntimeError(('app startup',list(errors)))
        try:
            if 'jvm_memory' in local_get(metrics,'/actuator/prometheus'):
                break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError(('startup timeout',list(errors)))
    time.sleep(1)
    pw='A1!'+secrets.token_hex(7)
    auth={'LAB_PASSWORD':pw}
    for i in range(1,5):
        email=f'load{i}@fixture.invalid'
        local_get(web,'/api/users',dict(email=email,name=f'Fixture{i}',password=pw))
        auth[f'LAB_EMAIL_{i}']=email
    assert sql("select count(*) from users where role='USER';")=='4'
    sql((here/'seed.sql').read_text())
    return web,metrics,auth


def main():
    global jar
    jar, = [p for p in (root/'build/libs').glob('*.jar') if not p.name.endswith('-plain.jar')]
    k6 = shutil.which('k6')
    assert k6 and shutil.which('sandbox-exec')
    import sys
    with tempfile.TemporaryDirectory(prefix='playlist-d-') as folder:
        tmp=Path(folder)
        docker('network','create','--internal',prefix)
        try:
            print('Isolated network',prefix,'JAR',hashlib.sha256(jar.read_bytes()).hexdigest()[:16])
            assert docker('network','inspect',prefix,'--format','{{.Internal}}')=='true'
            web,metrics,auth=initialize(tmp)
            print('Four synthetic users ready')
            compare = '--compare-sort' in sys.argv
            if compare or '--playlist-b' in sys.argv:
                from playlist_b import run_steps
                target = (root/'build'/'sort-test'/out.name[:-2] if compare
                          else out.with_name(out.name[:-1]+'B70k'))
                run_steps(tmp, web, metrics, auth, sql, local_get, k6, env, target, docker, db, compare)
            elif '--check' not in sys.argv:
                from experiment import experiment
                experiment(tmp,web,metrics,auth,sql=sql,fetch=local_get,k6=k6,env=env,out=out)
        finally:
            if app and app.poll() is None:
                app.terminate()
                try:
                    app.wait(timeout=15)
                except sp.TimeoutExpired:
                    app.kill()
                    app.wait()
            for bridge in bridges:
                bridge.shutdown()
                bridge.server_close()
            for cid in reversed(created):
                docker('rm','-fv',cid)
            docker('network','rm',prefix)
            print('Temporary containers and network removed')


if __name__=='__main__':
    main()
