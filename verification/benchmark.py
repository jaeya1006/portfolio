"""Local-only DART Insight benchmark for macOS/Homebrew. No external APIs or existing databases."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REV = '300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e'
FIELDS = 'analyses,round,mode,clients,window_s,elapsed_s,requests,errors,p50_ms,p95_ms,p99_ms,rps'


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@contextmanager
def service(cmd, **options):
    with sp.Popen(cmd, **options) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(30)
                except sp.TimeoutExpired:
                    proc.kill()


@contextmanager
def database(tmp, log):
    prefix = Path(shutil.which('mariadbd')).resolve().parents[1]
    sock = '--socket=' + str(tmp / 'db.sock')
    data = '--datadir=' + str(tmp / 'data')
    sp.run(['mariadb-install-db', '--no-defaults', '--basedir=' + str(prefix), data,
            '--skip-test-db', '--auth-root-authentication-method=socket'], check=True,
           stdout=log, stderr=log)
    p = port()
    command = ['mariadbd', '--no-defaults', data, sock, '--pid-file=' + str(tmp / 'db.pid'),
               '--bind-address=127.0.0.1', '--port=' + str(p), '--skip-name-resolve',
               '--innodb-buffer-pool-size=128M']
    cli = ['mariadb', '--no-defaults', '--protocol=socket', sock, '--batch', '--skip-column-names']
    with service(command, stdout=log, stderr=log) as db:
        for _ in range(160):
            if db.poll() is not None:
                raise RuntimeError('Temporary database stopped')
            if sp.run(cli + ['-e', 'SELECT 1'], capture_output=True).returncode == 0:
                break
            time.sleep(.25)
        else:
            raise RuntimeError('Temporary DB did not start')
        password = secrets.token_hex(20)
        sp.run(cli, input=f"""SELECT VERSION();
                CREATE DATABASE bench CHARACTER SET utf8mb4;
                CREATE USER 'bench'@'127.0.0.1' IDENTIFIED BY '{password}';
                GRANT ALL ON bench.* TO 'bench'@'127.0.0.1';""", text=True, check=True)
        yield cli + ['bench'], {'DB_URL': f'jdbc:mariadb://127.0.0.1:{p}/bench',
                                'DB_USERNAME': 'bench', 'DB_PASSWORD': password}


def build(repo, tmp, log):
    if sp.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip() != REV:
        raise ValueError('Check out the documented revision first')
    app = tmp / 'backend'
    app.mkdir()
    for name in ['build.gradle', 'settings.gradle', 'gradlew', 'gradle', 'src/main', 'lombok.config']:
        src = repo / 'backend' / name
        if src.is_dir():
            shutil.copytree(src, app / name)
        else:
            shutil.copy2(src, app / name)
    for ttl in [600, 0]:
        if ttl == 0:
            path = app / 'src/main/java/com/dartinsight/stats/service/ServiceStatsService.java'
            source = path.read_text()
            if source.count('Duration.ofMinutes(10)') != 1:
                raise ValueError('Unexpected cache duration in source')
            path.write_text(source.replace('Duration.ofMinutes(10)', 'Duration.ZERO'))
        sp.run(['./gradlew', '--offline', 'bootJar'], cwd=app, stdout=log, stderr=log, check=True)
        shutil.copy2(next((app / 'build/libs').glob('*.jar')), tmp / f'{ttl}.jar')
    sp.run(['javac', '-d', tmp, HERE / 'StatsProbe.java'], check=True)


@contextmanager
def api(tmp, log, db, ttl):
    p = port()
    cmd = ['java', '-Xms256m', '-Xmx1g', '-jar', tmp / f'{ttl}.jar', '--server.address=127.0.0.1',
           f'--server.port={p}', '--spring.datasource.hikari.maximum-pool-size=10',
           '--app.opendart.corp-code-sync=never', '--app.featured.sync=never',
           '--app.season-changes.enabled=false', '--app.reports.polling-interval=1d',
           '--app.opendart.base-url=http://127.0.0.1:1', '--app.data-go-kr.base-url=http://127.0.0.1:1',
           '--app.ai-server.base-url=http://127.0.0.1:1', '--app.naver-search.base-url=http://127.0.0.1:1']
    env = {'PATH': os.environ['PATH'], 'HOME': os.environ['HOME'], 'LANG': 'en_US.UTF-8',
           'JWT_SECRET': secrets.token_hex(32), **db}
    with service(cmd, cwd=tmp, stdout=log, stderr=log, env=env) as proc:
        for _ in range(240):
            if proc.poll() is not None:
                raise RuntimeError('Application stopped')
            try:
                with socket.create_connection(('127.0.0.1', p), timeout=1):
                    break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError('Application did not start')
        yield p


def check(p, rows):
    conn = http.client.HTTPConnection('127.0.0.1', p, timeout=30)
    conn.request('GET', '/api/stats')
    res = conn.getresponse()
    body = json.loads(res.read())
    conn.close()
    if res.status != 200 or [body[k] for k in ('listedCompanies','completedAnalyses','textChanges')] != [2727,rows,rows*1435]:
        raise RuntimeError('Invalid response')


def run(repo, output):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='stats-') as directory, output.open('x') as csv:
        tmp = Path(directory)
        with output.with_suffix('.log').open('x') as log:
            build(repo, tmp, log)
            with database(tmp, log) as (cli, db):
                print(FIELDS, file=csv, flush=True)
                first, expand = (HERE / 'seed.sql').read_text().split('-- EXPAND')
                for low, high in [(1, 100), (101, 1000)]:
                    with ExitStack() as stack:
                        off = stack.enter_context(api(tmp, log, db, 0))
                        if low == 1:
                            sp.run(cli, input=first, text=True, check=True)
                        sql = f'SET @first_row={low}, @last_row={high};\n' + expand
                        sp.run(cli, input=sql, text=True, check=True)
                        on = stack.enter_context(api(tmp, log, db, 600))
                        for p in (off, on):
                            check(p, high)
                        print('Collecting sample for', high, flush=True)
                        sp.run(['java', '-Xmx768m', '-cp', tmp, 'StatsProbe', str(high), str(off), str(on)],
                               cwd=tmp, stdout=csv, check=True, timeout=450)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 benchmark.py path/to/dart-insight new-output.csv')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
