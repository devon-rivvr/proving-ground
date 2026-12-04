# Test image for psf/black: dependencies only. The black source is mounted at /repo
# and imported from /repo/src, so a reversed checkout needs no reinstall.
FROM python:3.12-slim
RUN pip install --no-cache-dir \
    "click>=8.0.0" "mypy-extensions>=0.4.3" "packaging>=22.0" "pathspec>=1.0.0" \
    "platformdirs>=2" "pytokens~=0.4.0" "aiohttp>=3.10" \
    "pytest>=7.4.3" "pytest-xdist>=3.0.2"
ENV PYTHONPATH=/repo/src PYTHONWARNDEFAULTENCODING=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /repo
# Stub the version file that hatch-vcs would generate on install, then run the
# suite the way black's tox config does (without the jupyter extra).
CMD ["sh", "-c", "[ -f src/_black_version.py ] || echo 'version = \"0.0.0+spike\"' > src/_black_version.py; pytest tests --run-optional no_jupyter -n auto -q -p no:cacheprovider --junitxml=/out/junit.xml"]
