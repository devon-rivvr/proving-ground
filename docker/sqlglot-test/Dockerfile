# Test image for tobymao/sqlglot: dependencies only. The sqlglot source is mounted at
# /repo and imported from there, so a reversed checkout needs no reinstall.
# requirements.txt is a lock pinned to a merge date (proving_ground.env).
FROM python:3.12-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
ENV PYTHONPATH=/repo PYTHONDONTWRITEBYTECODE=1
WORKDIR /repo
# sqlglot runs its suite with unittest; pytest runs the same tests and writes JUnit.
# The C extension's tests are left out: the extension is optional and not built here.
# Four workers, not one per core: with ten, the executor's TPC-H and TPC-DS tests ran the
# Docker VM out of memory and their workers crashed, which made tests look broken.
CMD ["sh", "-c", "pytest tests -n 4 -q -p no:cacheprovider --ignore=tests/test_sqlglotc.py --junitxml=/out/junit.xml"]
