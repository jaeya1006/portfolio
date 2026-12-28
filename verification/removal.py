"""Repeat the original three-request MockMvc scenario, observing results in a temporary copy only."""
import csv
import os
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path
from benchmark import REV, database

METHOD = 'concurrentRemovesOfSameCompanyAllSucceed'
ITERATIONS = 10


def observe(source):
    # Keep the original setup, login, add, and sendTogether methods. Record all iterations,
    # including non-204 responses, rather than stopping at the first failed assertion.
    pos = source.index('void ' + METHOD)
    start = source.rindex('    @Test', 0, pos)
    end = source.index('\n    }', pos)
    method = source[pos:end].replace('assertThat(sendTogether', 'var codes = sendTogether')
    method = method.split(')).containsOnly(204);')[0] + ');'
    method += """
        var remaining = jdbc.queryForObject("SELECT COUNT(*) FROM favorite_company", Integer.class);
        java.nio.file.Files.writeString(java.nio.file.Path.of("removes.csv"),
                codes.get(0)+","+codes.get(1)+","+codes.get(2)+","+remaining+System.lineSeparator(),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
"""
    return source[:start] + f'    @org.junit.jupiter.api.RepeatedTest({ITERATIONS})\n    ' + method + source[end:]


def run(repo, output):
    if sp.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip() != REV:
        raise ValueError('Check out the documented revision first')
    sp.run(['git','-C',repo,'diff','--quiet','HEAD','--','backend'], check=True)
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='favorite-') as directory, \
            output.open('x') as results, output.with_suffix('.log').open('x') as log:
        tmp = Path(directory)
        app = tmp / 'backend'
        app.mkdir()
        for name in ['build.gradle','settings.gradle','gradlew','gradle','src','lombok.config']:
            source = repo / 'backend' / name
            (shutil.copytree if source.is_dir() else shutil.copy2)(source, app / name)
        test = app / 'src/test/java/com/dartinsight/favorite/controller/FavoriteCompanyApiTest.java'
        test.write_text(observe(test.read_text()))
        service = app / 'src/main/java/com/dartinsight/favorite/service/FavoriteCompanyService.java'
        before = service.read_text()
        lock = 'userService.lock(userId);'
        if before.count(lock) != 2:
            raise ValueError('Check the current implementation')
        add, remove = before.split('public void remove(')
        variant = add + 'public void remove(' + remove.replace(lock, 'userService.requireExisting(userId);', 1)
        writer = csv.writer(results,lineterminator='\n')
        writer.writerow(['mode','round','status_1','status_2','status_3','remaining_rows','meets_contract'])
        with database(tmp,log) as (cli,db):
            for mode, source in [('without_remove_lock',variant),('original',before)]:
                schema = 'case_' + mode
                sp.run(cli, input=f"""CREATE DATABASE {schema} CHARACTER SET utf8mb4;
                    GRANT ALL ON {schema}.* TO 'bench'@'127.0.0.1';""", text=True, check=True)
                env = {k:os.environ[k] for k in ['PATH','HOME','LANG','JAVA_HOME'] if k in os.environ}
                env.update(TEST_DB_URL=db['DB_URL'].rsplit('/',1)[0]+'/'+schema,
                           TEST_DB_USERNAME='bench', TEST_DB_PASSWORD=db['DB_PASSWORD'])
                service.write_text(source)
                record = app / 'removes.csv'
                if record.exists():
                    record.rename(app / 'first.csv')
                sp.run(['./gradlew','--offline','test','--rerun','--tests','*FavoriteCompanyApiTest.' + METHOD],
                       cwd=app, env=env, check=True, stdout=log, stderr=log, timeout=180)
                rows = list(csv.reader(record.read_text().splitlines()))
                if len(rows) != ITERATIONS:
                    raise ValueError('Missing observation')
                passed = 0
                for idx, row in enumerate(rows,1):
                    values = list(map(int,row))
                    ok = values == [204,204,204,0]
                    writer.writerow([mode,idx,*values,int(ok)])
                    passed += int(ok)
                print(mode, passed, 'of', len(rows), 'met the contract', flush=True)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 -B removal.py path/to/dart-insight new-output.csv')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
