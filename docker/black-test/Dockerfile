# Test image for psf/black: dependencies only. The black source is mounted at /repo
# and imported from /repo/src, so a reversed checkout needs no reinstall.
# requirements.txt is black's test environment: unpinned for the black pack, or a lock
# pinned to a merge date for the black-at-merge pack (proving_ground.env).
FROM python:3.12-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
ENV PYTHONPATH=/repo/src PYTHONWARNDEFAULTENCODING=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /repo
# Stub the version file that hatch-vcs would generate on install, then run the
# suite the way black's tox config does (without the jupyter extra).
CMD ["sh", "-c", "[ -f src/_black_version.py ] || echo 'version = \"0.0.0+spike\"' > src/_black_version.py; pytest tests --run-optional no_jupyter -n auto -q -p no:cacheprovider --junitxml=/out/junit.xml"]
