"""Compare the AuthProvider fix using the same StrictMode regression test in a disposable UI copy."""
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

BASE = '300e0209ac51f3d9681e8f9ffd940fe3bbbadf0e'
BEFORE = 'bab566d9c4e15b4be87a0feaafb3213e420b118e'
FIX = '3c21c6721a21413f097051f89f1312a66563cd3e'
CODE = 'src/shared/auth/AuthProvider.tsx'
TEST = 'src/shared/auth/AuthProvider.test.tsx'
FIELDS = ['component_revision','test_revision','frontend_base','tests','passed',
          'failed','strict_mode_mock_api_calls']


def extract(repo, ref, name):
    return sp.check_output(['git','-C',repo,'show',ref + ':frontend/' + name])


def summary(ref, report):
    data = json.loads(report.read_text())
    cases = data['testResults'][0]['assertionResults']
    strict, = [case for case in cases if 'StrictMode' in case['title']]
    if strict['status'] == 'passed':
        n = 1  # the pinned test explicitly checks toHaveBeenCalledTimes(1)
    else:
        found = re.search(r'but got (\d+) times', ' '.join(strict['failureMessages']))
        if not found:
            raise ValueError('Failed for a reason other than the call count')
        n = int(found.group(1))
    counts = [data[k] for k in ['numTotalTests','numPassedTests','numFailedTests']]
    if counts != ([2,1,1] if ref == BEFORE else [2,2,0]) or n != (2 if ref == BEFORE else 1):
        raise ValueError('Unexpected test outcome')
    return [ref,FIX,BASE,*counts,n]


def run(repo, output):
    if sp.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip() != BASE:
        raise ValueError('Check out the documented base revision first')
    sp.run(['git','-C',repo,'diff','--quiet','HEAD','--','frontend'],check=True)
    frontend = repo / 'frontend'
    if not (frontend/'node_modules/.bin/vitest').exists():
        raise ValueError('Run npm ci in the isolated frontend checkout first')
    with tempfile.TemporaryDirectory(prefix='auth-') as directory, output.open('x') as results:
        app = Path(directory)
        shutil.copytree(frontend / 'src', app / 'src')
        for pattern in ['package.json','vite.config.ts','tsconfig*.json']:
            for file in frontend.glob(pattern):
                shutil.copy2(file,app / file.name)
        (app / 'node_modules').symlink_to(frontend / 'node_modules',target_is_directory=True)
        (app / TEST).write_bytes(extract(repo,FIX,TEST))
        writer = csv.writer(results,lineterminator='\n')
        writer.writerow(FIELDS)
        for ref in (BEFORE,FIX):
            (app / CODE).write_bytes(extract(repo,ref,CODE))
            result = app / (ref + '.json')
            proc = sp.run(['npm','test','--',TEST,'--reporter=json','--outputFile='+str(result)],
                          cwd=app, timeout=120)
            if proc.returncode != int(ref == BEFORE):
                raise ValueError('Unexpected test exit code')
            writer.writerow(summary(ref,result))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 -B restore.py path/to/dart-insight new-result.csv')
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
