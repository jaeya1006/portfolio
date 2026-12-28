"""Run selected suites on disposable H2 and MariaDB instances, then run three independent checks."""
from pathlib import Path
import csv
import os
import shutil
import subprocess as sp
import sys
import tempfile
from xml.etree import ElementTree as ET
from benchmark import HERE, REV, database

DELIVERY = '8cf27de19f0d7e3199faef8d1fb2bdc57057a5b8'
PROJECTS = [
    ('shinhan-delivery', DELIVERY, '', ['*DeliveryCancellation*Test', '*DeliveryTimeout*Test'],
     18, ['SettlementRollbackTest']),
    ('dart-insight', REV, 'backend', ['*FavoriteCompanyApiTest', '*NewsCallUsageStoreTest',
     '*CompanyNewsApiTest', '*ServiceStats*Test', '*SeasonChange*Test', '*NotificationApiTest',
     '*SessionApiTest'], 35, ['NewsBudgetRaceTest', 'NotificationBoundaryTest'])
]


def run(source, dest):
    with dest.open('x') as output, dest.with_suffix('.log').open('x') as log:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(['project','revision','class','db','tests','failures','errors','skipped','source'])
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='checks-') as folder:
            tmp = Path(folder)
            with database(tmp, log) as (cli, db):
                version = sp.check_output(cli + ['-e', 'SELECT VERSION()'], text=True).strip().split('-')[0]
                for i, (project, revision, subpath, suite, count, extra) in enumerate(PROJECTS):
                    repo = source / project
                    if sp.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip() != revision:
                        raise ValueError('Check out the documented revision of '+project)
                    sp.run(['git', '-C', repo, 'diff', '--quiet', 'HEAD', '--', subpath or '.'], check=True)
                    app = tmp / project
                    app.mkdir()
                    for name in ['build.gradle','settings.gradle','gradlew','gradle','src','lombok.config']:
                        src = repo / subpath / name
                        if src.is_dir():
                            shutil.copytree(src, app / name)
                        elif src.is_file():
                            shutil.copy2(src, app / name)

                    for variant in ['h2', 'maria', 'extra']:
                        env = {key:os.environ[key] for key in ['PATH','HOME','LANG','JAVA_HOME'] if key in os.environ}
                        cases, expected = suite, count
                        label = 'H2'
                        if variant != 'h2':
                            label = 'MariaDB ' + version
                            schema = f'checks{i}{variant}'
                            sp.run(cli, input=f"""CREATE DATABASE {schema} CHARACTER SET utf8mb4;
                                GRANT ALL ON {schema}.* TO 'bench'@'127.0.0.1';""", text=True, check=True)
                            url = db['DB_URL'].rsplit('/', 1)[0] + '/' + schema
                            env.update(SPRING_DATASOURCE_URL=url, SPRING_DATASOURCE_USERNAME='bench',
                                       SPRING_DATASOURCE_PASSWORD=db['DB_PASSWORD'],
                                       SPRING_DATASOURCE_DRIVER_CLASS_NAME='org.mariadb.jdbc.Driver',
                                       TEST_DB_URL=url, TEST_DB_USERNAME='bench', TEST_DB_PASSWORD=db['DB_PASSWORD'])
                        if variant == 'extra':
                            checks = app / 'src/test/java/portfolio/checks'
                            checks.mkdir(parents=True)
                            for check in extra:
                                shutil.copy2(HERE / (check+'.java'), checks)
                            cases = [f'portfolio.checks.{check}' for check in extra]
                            expected = len(extra)
                        cmd = ['./gradlew','--offline','test','--rerun']
                        for pattern in cases:
                            cmd.extend(['--tests', pattern])
                        print(project, variant, flush=True)
                        sp.run(cmd, cwd=app, env=env, check=True, stdout=log, stderr=log, timeout=300)
                        tested = 0
                        for file in sorted((app / 'build/test-results/test').glob('TEST-*.xml')):
                            suite_result = ET.parse(file).getroot()
                            name = suite_result.get('name')
                            numbers = [int(suite_result.get(key)) for key in ('tests','failures','errors','skipped')]
                            if sum(numbers[1:]) != 0:
                                raise ValueError('Check failed: '+name)
                            tested += numbers[0]
                            path = Path(subpath) / 'src/test/java' / (name.replace('.','/')+'.java')
                            link = f'https://github.com/ShinhanDSProject/{project}/blob/{revision}/{path}'
                            if variant == 'extra':
                                link = f'https://github.com/jaeya1006/portfolio/blob/main/verification/{name.split(".")[-1]}.java'
                            writer.writerow([project,revision,name.split('.')[-1],label,*numbers,link])
                        if tested != expected:
                            raise ValueError(f'Expected {expected}, got {tested}')
                        print('Passed:',tested, flush=True)
                        output.flush()


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 verify.py parent-of-both-repos new-output.csv')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
