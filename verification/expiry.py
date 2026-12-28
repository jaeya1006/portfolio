"""Probe the real ten-minute stats TTL and a local-only refresh guard on a private database."""
import csv
import http.client
import json
import math
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from benchmark import HERE, api, build, database

FIELDS = ('round','mode','phase','clients','wait_s','ok','distinct_counted_at',
          'company_counts','analysis_counts','change_counts','p50_ms','p95_ms')
N = 50


def sql(cli, statement):
    return sp.check_output(cli + ['--raw', '-e', statement], text=True).strip()


def guarded_copy(tmp, log):
    # The prior build left the TTL-zero *copy* in this temporary directory.
    app = tmp / 'backend'
    path = app / 'src/main/java/com/dartinsight/stats/service/ServiceStatsService.java'
    source = path.read_text()
    begin, end = source.index('        ServiceStats counted ='), source.index('        return counted;')
    end += len('        return counted;')
    block = '''        synchronized (cached) {
            now = LocalDateTime.now(clock);
            last = cached.get();
            if (last != null && last.freshAt(now, TTL)) {
                return last;
            }
''' + '\n'.join('    ' + line for line in source[begin:end].splitlines()) + '\n        }'
    path.write_text((source[:begin] + block + source[end:]).replace('Duration.ZERO', 'Duration.ofMinutes(10)'))
    sp.run(['./gradlew','--offline','bootJar'], cwd=app, stdout=log, stderr=log, check=True)
    shutil.copy2(next((app / 'build/libs').glob('*.jar')), tmp / 'guard.jar')


def burst(cli, port, n):
    # Only a temporary DB is used. Log only the brief request window and retain no raw log.
    gate = threading.Barrier(n + 1, timeout=30)

    def request(_):
        client = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
        try:
            client.connect()
            gate.wait()
            start = time.perf_counter()
            client.request('GET', '/api/stats')
            res = client.getresponse()
            body = json.loads(res.read())
            elapsed = (time.perf_counter() - start) * 1000
            actual = [body[k] for k in ('listedCompanies','completedAnalyses','textChanges')]
            if res.status != 200 or actual != [2727, 1000, 1435000]:
                raise RuntimeError('Wrong response')
            return elapsed, body['countedAt']
        finally:
            client.close()

    with ThreadPoolExecutor(n) as pool:
        items = [pool.submit(request, i) for i in range(n)]
        sql(cli, "SET GLOBAL log_output='TABLE'; TRUNCATE TABLE mysql.general_log; SET GLOBAL general_log=ON")
        try:
            gate.wait()
            samples = [f.result(timeout=40) for f in items]
        finally:
            sql(cli, 'SET GLOBAL general_log=OFF')
    queries = sql(cli, """SELECT argument FROM mysql.general_log
        WHERE command_type IN ('Query','Execute') AND LOWER(argument) LIKE '%count(%'
        AND user_host LIKE 'bench%'""")
    counts = [len(re.findall(r'\bfrom\s+' + table + r'\b', queries, re.I))
              for table in ('company','analysis','text_change')]
    timestamps = set(item[1] for item in samples)
    # More than one refresh can share a timestamp. The DB log is authoritative.
    if len(set(counts)) != 1 or len(timestamps) > max(1, counts[0]):
        raise ValueError(f'Count queries and distinct timestamps disagree: {counts}, {len(timestamps)}')
    times = sorted(item[0] for item in samples)
    return [len(samples),len(timestamps),*counts,*(round(times[math.ceil(n*q)-1],3) for q in (.50,.95))]


def run(repo, output, rounds):
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='expiry-') as directory, \
            output.open('x') as results, output.with_suffix('.log').open('x') as log:
        tmp = Path(directory)
        sp.run(['git','-C',repo,'diff','--quiet','HEAD','--','backend'], check=True)
        build(repo, tmp, log)
        guarded_copy(tmp, log)
        writer = csv.writer(results, lineterminator='\n')
        writer.writerow(FIELDS)
        with database(tmp, log) as (cli, db), ExitStack() as stack:
            ports = {'original':stack.enter_context(api(tmp,log,db,600))}
            a,b = (HERE / 'seed.sql').read_text().split('-- EXPAND')
            sql(cli, a + 'SET @first_row=1, @last_row=1000;\n' + b)
            ports['guard'] = stack.enter_context(api(tmp,log,db,'guard'))
            for r in range(rounds + 1):
                gap = 0
                if r:
                    start = time.time()
                    while time.time() - start < 601:
                        time.sleep(min(5, max(0, 601 - (time.time() - start))))
                    gap = round(time.time() - start, 3)
                for name in (list(reversed(ports)) if r % 2 else ports):
                    for phase in (['expired','hit'] if r else ['first','hit']):
                        n = 1 if phase == 'first' else N
                        data = burst(cli, ports[name], n)
                        if (data[2] == 0) != (phase == 'hit') or (name == 'guard' and data[2] > 1):
                            raise RuntimeError('Unexpected group of COUNT statements: ' + str(data))
                        row = [r,name,phase,n,gap if phase == 'expired' else 0,*data]
                        print(*row, flush=True)
                        writer.writerow(row)
                        results.flush()


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 -B expiry.py path/to/dart-insight new-output.csv')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), 2)
