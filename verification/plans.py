"""Run MariaDB ANALYZE FORMAT=JSON on a disposable Flyway schema only."""
from pathlib import Path
import json
import statistics
import subprocess as sp
import sys
import tempfile
from benchmark import HERE, REV, api, build, database

# The first two statements express the corresponding JPA counts. The last is the JDBC SQL.
QUERIES = {
    'listed': ('SELECT COUNT(id) FROM company WHERE stock_code IS NOT NULL', 2727),
    'completed': ("SELECT COUNT(id) FROM analysis WHERE status = 'COMPLETED'", 1000),
    'changes': ("SELECT COUNT(*) FROM text_change t JOIN analysis a"
                " ON a.id = t.analysis_id WHERE a.status = 'COMPLETED'", 1435000)
}


def measure(cli):
    def query(statement):
        return sp.check_output(cli + ['--raw','-e',statement], text=True).strip()

    result = {'revision': REV, 'version': query('SELECT VERSION()').split('-')[0], 'plans': []}
    for label in ['as_built','candidate_status_index']:
        if label == 'candidate_status_index':
            query('CREATE INDEX probe_status ON analysis (status)')
        query('ANALYZE TABLE company, analysis, text_change')
        for name, (statement, expected) in QUERIES.items():
            if int(query(statement)) != expected:
                raise ValueError('Wrong count: ' + name)
            samples = []
            for _ in range(7):
                plan = json.loads(query('ANALYZE FORMAT=JSON ' + statement))
                samples.append(plan['query_block']['r_total_time_ms'])
            median = statistics.median(samples)
            print(label, name, median, 'ms', flush=True)
            result['plans'].append(dict(schema=label, name=name, sql=statement, rows=expected,
                                        all_ms=samples, median_ms=median, final_plan=plan))
    return result


def run(repo, dest):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='plans-') as directory, \
            dest.open('x') as output, dest.with_suffix('.log').open('x') as log:
        tmp = Path(directory)
        sp.run(['git','-C',repo,'diff','--quiet','HEAD','--','backend'], check=True)
        build(repo,tmp,log)
        with database(tmp,log) as (cli, db):
            with api(tmp,log,db,600):
                # Wait until the original application has applied the full migration set.
                sp.run(cli, input='SELECT COUNT(*) FROM text_change;', text=True, check=True)
            a,b = (HERE / 'seed.sql').read_text().split('-- EXPAND')
            sp.run(cli, input=a + 'SET @first_row=1, @last_row=1000;\n' + b, text=True, check=True)
            json.dump(measure(cli), output, indent=2)
            output.write('\n')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 -B plans.py path/to/dart-insight new-output.json')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
