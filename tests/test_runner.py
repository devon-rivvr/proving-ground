import json
import subprocess
from pathlib import Path

from proving_ground.runner import reset_tests, transcript_efforts, workspace_diff
from proving_ground.shell import read_output, sh, write_output


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def test_reset_tests_discards_every_agent_change_under_tests(tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    (clone / "tests" / "data").mkdir(parents=True)
    (clone / "src").mkdir()
    (clone / "src" / "lib.py").write_text("fixed = True\n")
    (clone / "tests" / "test_pr.py").write_text("pr test\n")
    (clone / "tests" / "test_other.py").write_text("strict assert\n")
    (clone / "tests" / "data" / "case.txt").write_text("case\n")
    git(clone, "init", "-q")
    git(clone, "add", ".")
    git(clone, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "main")
    head = git(clone, "rev-parse", "HEAD").strip()

    tree = tmp_path / "graded"
    (tree / "tests" / "data").mkdir(parents=True)
    (tree / "src").mkdir()
    (tree / "src" / "lib.py").write_text("agent fix\n")
    (tree / "tests" / "test_other.py").write_text("weakened assert\n")  # edited by the agent
    (tree / "tests" / "test_agent.py").write_text("added by the agent\n")
    # test_pr.py is missing (reversed) and data/case.txt was deleted by the agent.

    reset_tests(clone, head, "tests/", tree)

    assert (tree / "src" / "lib.py").read_text() == "agent fix\n"
    assert (tree / "tests" / "test_other.py").read_text() == "strict assert\n"
    assert (tree / "tests" / "test_pr.py").read_text() == "pr test\n"
    assert (tree / "tests" / "data" / "case.txt").read_text() == "case\n"
    assert not (tree / "tests" / "test_agent.py").exists()


def test_workspace_diff_includes_new_files_and_replays(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / "lib.py").write_text("a = 1\n")
    git(work, "init", "-q")
    git(work, "add", ".")
    git(work, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "base")
    (work / "lib.py").write_text("a = 2\n")
    (work / "new_module.py").write_text("b = 1\n")

    diff, stat = workspace_diff(work)

    assert "b/new_module.py" in diff
    assert any("new_module.py" in line for line in stat)
    replay = tmp_path / "replay"
    git(tmp_path, "clone", "-q", str(work), str(replay))
    subprocess.run(["git", "apply", "-"], cwd=replay, input=diff, text=True, check=True)
    assert (replay / "lib.py").read_text() == "a = 2\n"
    assert (replay / "new_module.py").read_text() == "b = 1\n"


def test_workspace_diff_keeps_crlf_line_endings(tmp_path: Path) -> None:
    """A diff of a CRLF file must keep its carriage returns, or it no longer applies."""
    work = tmp_path / "work"
    work.mkdir()
    (work / "crlf.py").write_bytes(b"a = 1\r\nb = 2\r\n")
    git(work, "init", "-q")
    git(work, "add", ".")
    git(work, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "base")
    (work / "crlf.py").write_bytes(b"a = 1\r\nb = 3\r\n")

    diff, _ = workspace_diff(work)
    patch = tmp_path / "agent.diff"
    write_output(patch, diff)

    replay = tmp_path / "replay"
    git(tmp_path, "clone", "-q", "-c", "core.autocrlf=false", str(work), str(replay))
    subprocess.run(["git", "apply", "-"], cwd=replay, input=read_output(patch), check=True)
    assert (replay / "crlf.py").read_bytes() == b"a = 1\r\nb = 3\r\n"


def test_sh_keeps_carriage_returns() -> None:
    assert sh("printf", "a\\r\\nb\\r\\n").stdout == "a\r\nb\r\n"
    assert sh("cat", input="x\r\n").stdout == "x\r\n"


def test_transcript_efforts_reads_assistant_turns(tmp_path: Path) -> None:
    session = tmp_path / "projects" / "-work"
    session.mkdir(parents=True)
    events = [
        {"type": "user", "effort": "low"},
        {"type": "assistant", "effort": "high"},
        {"type": "assistant", "effort": "high"},
        {"type": "assistant"},
    ]
    (session / "s.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
    assert transcript_efforts(tmp_path) == ["high"]
    assert transcript_efforts(tmp_path / "missing") == []
