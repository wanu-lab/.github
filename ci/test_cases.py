"""일부러 틀리게 만든 것이 정말 빨간색이 되는지 본다.

재사용 워크플로의 명령을 그대로 돌려(run_steps.py), 멈춘 단계가 예상과 같은지 비교한다.
CI_TEST_SKIP_TOOLS=1 이면 「도구 받기」를 건너뛰고 PATH 의 프로그램을 쓴다(노트북에서 돌릴 때).
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

import run_steps

HERE = Path(__file__).resolve().parent
TOOLS = "도구 받기"
# 진짜가 아니라 아무렇게나 만든 글자다. 어느 회사의 열쇠 모양도 아니다. 이 파일이 검사에 걸리지 않게 나눠 둔다.
# 값 안에 test 같은 단어가 있으면 gitleaks 가 가짜로 보고 넘기므로, 가짜라는 표시는 이름에 적는다
FAKE_VALUE = "q7Zk2vXw9" + "RmB4tYc8" + "LpH3nDs6"
FAKE = f'fake_for_ci_api_key = "{FAKE_VALUE}"\n'


def git(folder, *args):
    subprocess.run(
        ["git", "-c", "user.name=ci", "-c", "user.email=ci@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=folder, check=True, capture_output=True,
    )  # fmt: skip


def commit(folder, name, text):
    (folder / name).write_text(text, encoding="utf-8")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", name)


def repo(folder):
    git(folder, "init", "-q", "-b", "main")
    commit(folder, "a.txt", "hello\n")


def secret_now(folder):
    repo(folder)
    commit(folder, "config.py", FAKE)


def secret_deleted(folder):
    secret_now(folder)
    commit(folder, "config.py", "\n")


def secret_allowed(folder):
    repo(folder)
    commit(folder, "config.py", FAKE.replace("\n", "  # gitleaks:allow\n"))


def secret_other_branch(folder):
    repo(folder)
    git(folder, "switch", "-qc", "other")
    commit(folder, "config.py", FAKE)
    git(folder, "switch", "-q", "main")


def secret_in_merge(folder):
    repo(folder)
    git(folder, "switch", "-qc", "other")
    commit(folder, "b.txt", "b\n")
    git(folder, "switch", "-q", "main")
    commit(folder, "c.txt", "c\n")
    git(folder, "merge", "-q", "--no-commit", "--no-ff", "other")
    commit(folder, "config.py", FAKE)


def secret_utf16(folder):
    # PowerShell 5.1 의 > 는 UTF-16 파일을 만든다. 다음 커밋에서 지워도 기록에는 남는다
    repo(folder)
    (folder / "설정").mkdir()
    (folder / "설정" / ".env").write_text(FAKE, encoding="utf-16")
    commit(folder, "b.txt", "b\n")
    (folder / "설정" / ".env").unlink()
    commit(folder, "c.txt", "c\n")


def utf16_no_secret(folder):
    repo(folder)
    (folder / "note.txt").write_text("안녕 hello\n", encoding="utf-16")
    commit(folder, "b.txt", "b\n")


def secret_no_diff(folder):
    repo(folder)
    (folder / ".gitattributes").write_text("*.py -diff\n", encoding="utf-8")
    commit(folder, "config.py", FAKE)


def shallow(folder):
    origin = folder.parent / f"{folder.name}-origin"
    origin.mkdir()
    secret_deleted(origin)
    folder.rmdir()
    git(origin, "clone", "-q", "--depth", "1", origin.as_uri(), str(folder))


def sample(kind, file=None, old="", new=""):
    def make(folder):
        shutil.copytree(HERE / "samples" / kind, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules", "dist", ".*cache", "__pycache__"))
        if file:
            path = folder / file
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise ValueError(f"{file} 에 {old!r} 이 없습니다")
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

    return make


ADD, TEST = "src/add.js", "test/add.test.js"
# 이름, 워크플로, 준비, 입력값, 멈춰야 하는 단계(None 은 초록색)
CASES = [
    ("비밀값 없음", "secret-scan", repo, {}, None),
    ("가짜 비밀값", "secret-scan", secret_now, {}, "비밀값"),
    ("가짜 비밀값을 다음 커밋에서 지움", "secret-scan", secret_deleted, {}, "비밀값"),
    ("gitleaks:allow 주석을 붙임", "secret-scan", secret_allowed, {}, "비밀값"),
    ("다른 브랜치의 가짜 비밀값", "secret-scan", secret_other_branch, {}, None),
    ("merge 커밋에만 있는 가짜 비밀값", "secret-scan", secret_in_merge, {}, "비밀값"),
    ("UTF-16 파일의 가짜 비밀값을 다음 커밋에서 지움", "secret-scan", secret_utf16, {}, "UTF-16 파일의 비밀값"),
    ("비밀값이 없는 UTF-16 파일", "secret-scan", utf16_no_secret, {}, None),
    (".gitattributes 의 -diff 로 가린 가짜 비밀값", "secret-scan", secret_no_diff, {}, "비밀값"),
    ("기록이 잘림", "secret-scan", shallow, {}, "기록이 모두 있는지"),
    ("정상", "node-ci", sample("node"), {}, None),
    ("lint 오류", "node-ci", sample("node", ADD, "return a", "var c = 1;\n  return a"), {}, "lint"),
    ("lint 오류지만 lint 를 끔", "node-ci", sample("node", ADD, "return a", "var c = 1;\n  return a"), {"lint": False}, None),
    ("형식 오류", "node-ci", sample("node", ADD, "a + b;", "a + b;  "), {}, "형식"),
    ("타입 오류", "node-ci", sample("node", ADD, "a + b", "String(a + b)"), {}, "타입"),
    ("실패하는 테스트", "node-ci", sample("node", TEST, "2), 3", "2), 4"), {}, "테스트"),
    ("build 실패", "node-ci", sample("node", "tools/build.js", 'mkdirSync("dist"', 'throw Error("x"'), {}, "build"),
    ("package.json 에 없는 명령", "node-ci", sample("node", "package.json", '"lint":', '"lint2":'), {}, "lint"),
    ("lock 파일과 다름", "node-ci", sample("node", "package.json", "5.9.3", "5.9.2"), {}, "설치"),
    ("정상", "python-ci", sample("python"), {}, None),
    ("형식 오류", "python-ci", sample("python", "calc.py", "a + b", "a+b"), {}, "형식"),
    ("문법 오류", "python-ci", sample("python", "calc.py", "b: int)", "b: int"), {"format": False, "ruff-select": "E9"}, "lint"),
    ("쓰지 않는 import", "python-ci", sample("python", "calc.py", "def add", "import os\n\n\ndef add"), {}, "lint"),
    ("실패하는 테스트", "python-ci", sample("python", "tests/test_calc.py", "== 3", "== 4"), {}, "테스트"),
    ("테스트가 하나도 없음", "python-ci", sample("python", "tests/test_calc.py", "def test_add", "def add_"), {}, "테스트"),
]  # fmt: skip

GOOD_RULES = (run_steps.WORKFLOWS / "self-test.yml").read_text(encoding="utf-8")
# Dependabot 이 SHA 를 바꿔도 되게 파일에서 읽는다
CHECKOUT = re.search(r"actions/checkout@\w+", GOOD_RULES)[0]
# 안전 규칙을 어긴 파일을 check_rules.py 가 잡는지: 이름, 바꿀 글, 바꾼 글
RULE_CASES = [
    ("SHA 대신 태그", CHECKOUT, "actions/checkout@v7"),
    ("재사용 워크플로를 태그로", "uses: ./.github/workflows/secret-scan.yml", "uses: wanu-lab/.github/.github/workflows/secret-scan.yml@v1.0.0"),
    ("pull_request_target", "  pull_request:", "  pull_request_target:"),
    ("secrets: inherit", "uses: ./.github/workflows/secret-scan.yml", "uses: ./.github/workflows/secret-scan.yml\n    secrets: inherit"),
    ("쓰기 권한", "contents: read", "contents: write"),
    ("job 에서 쓰기 권한", "  rules:", "  rules:\n    permissions: write-all"),
    ("우리 서버", "runs-on: ubuntu-latest", "runs-on: self-hosted"),
    ("container 를 태그로", "    timeout-minutes: 10\n", "    timeout-minutes: 10\n    container: node:24\n"),
    ("시간 제한 없음", "    timeout-minutes: 10\n", ""),
    ("시간 제한 11분", "timeout-minutes: 10", "timeout-minutes: 11"),
    ("persist-credentials 없음", "persist-credentials: false", "fetch-depth: 1"),
    ("옛 실행을 취소하지 않음", "cancel-in-progress: true", "cancel-in-progress: false"),
    ("run 안의 식", "run: actionlint -color", "run: echo ${{ github.head_ref }}"),
]


# pip 은 같은 Python 에 동시에 설치하면 깨진다
PIP = threading.Lock()


def step_case(root, number, case):
    name, workflow, make, inputs, want = case
    folder = root / str(number)
    folder.mkdir()
    make(folder)
    with PIP if workflow == "python-ci" else nullcontext():
        got, log = run_steps.run(workflow, folder, root / f"{number}-temp", inputs, lambda name: name != TOOLS)
    leaked = FAKE_VALUE in log or "example.invalid" in log
    return got == want and not leaked, f"{workflow}: {name} → {got or '초록색'}", log


def rule_case(root, number, case):
    name, old, new = case
    if old not in GOOD_RULES:
        raise ValueError(f"self-test.yml 에 {old!r} 이 없습니다")
    folder = root / f"rule-{number}"
    folder.mkdir()
    (folder / "x.yml").write_text(GOOD_RULES.replace(old, new), encoding="utf-8")
    r = subprocess.run([sys.executable, HERE / "check_rules.py", folder], capture_output=True, text=True, encoding="utf-8", check=False)
    log = r.stdout + r.stderr
    return r.returncode == 1 and "x.yml:" in log, f"안전 규칙: {name} → {log.strip().splitlines()[0]}", log


def get_tools(root):
    """도구를 한 번만 받아 모든 시험이 같이 쓴다."""
    for workflow in ("secret-scan", "python-ci"):
        failed, log = run_steps.run(workflow, root, root / "tools", want=lambda name: name == TOOLS)
        if failed:
            sys.exit(log)
    os.environ["PATH"] = os.pathsep.join([str(root / "tools" / "bin"), os.environ["PATH"]])


def main():
    bad = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, ThreadPoolExecutor(4) as pool:
        root = Path(temp)
        if not os.environ.get("CI_TEST_SKIP_TOOLS"):
            get_tools(root)
        jobs = [pool.submit(step_case, root, i, c) for i, c in enumerate(CASES)]
        jobs += [pool.submit(rule_case, root, i, c) for i, c in enumerate(RULE_CASES)]
        for job in jobs:
            ok, line, log = job.result()
            print("[맞음]" if ok else "[다름]", line)
            if not ok:
                bad += 1
                print(log)
    print(f"{len(jobs)}개 중 {len(jobs) - bad}개가 예상대로입니다")
    sys.exit(bool(bad))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
