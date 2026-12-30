"""워크플로 파일이 안전 규칙을 지키는지 본다. 쓰는 법: python check_rules.py <폴더>"""

import re
import sys
from pathlib import Path

import yaml

RUNNERS = {"ubuntu-latest"}  # GitHub 이 빌려주는 컴퓨터만. 우리 서버(self-hosted)는 쓰지 않는다
READ_ONLY = {"contents": "read"}


def check(path):
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    # YAML 은 on 을 참/거짓으로 읽는다
    on = doc.get("on", doc.get(True))
    events = set([on] if isinstance(on, str) else on or [])
    if "pull_request_target" in events:
        yield "pull_request_target 은 쓰지 않는다"
    if doc.get("permissions") != READ_ONLY:
        yield "맨 위에 permissions: contents: read 만 적는다"
    # 불러 쓰기만 하는 파일은 부르는 쪽이 정한다
    if events != {"workflow_call"} and (doc.get("concurrency") or {}).get("cancel-in-progress") is not True:
        yield "concurrency 의 cancel-in-progress: true 가 없다"
    for name, job in doc["jobs"].items():
        if job.get("permissions", READ_ONLY) not in (READ_ONLY, {}):
            yield f"{name}: job 의 권한을 넓히지 않는다"
        if job.get("secrets") == "inherit":
            yield f"{name}: secrets: inherit 은 쓰지 않는다"
        if "uses" in job:
            yield from pinned(name, job["uses"])
            continue
        if job.get("runs-on") not in RUNNERS:
            yield f"{name}: runs-on 은 {', '.join(RUNNERS)} 만 쓴다"
        if not isinstance(job.get("timeout-minutes"), int) or job["timeout-minutes"] > 10:
            yield f"{name}: timeout-minutes 는 10 이하로 적는다"
        for service in (job.get("services") or {}).values():
            if "@sha256:" not in service["image"]:
                yield f"{name}: 서비스 이미지를 @sha256: 으로 고정한다"
        container = job.get("container")
        if container and "@sha256:" not in (container if isinstance(container, str) else container.get("image", "")):
            yield f"{name}: container 이미지를 @sha256: 으로 고정한다"
        for step in job["steps"]:
            uses = step.get("uses")
            if uses:
                yield from pinned(name, uses)
                if uses.startswith("actions/checkout@") and (step.get("with") or {}).get("persist-credentials") is not False:
                    yield f"{name}: checkout 에 persist-credentials: false 를 적는다"
            # 밖에서 온 글이 명령으로 실행되지 않게, 값은 env 로만 넘긴다
            if "${{" in step.get("run", ""):
                yield f"{name}: run 안에 ${{{{ }}}} 를 쓰지 않고 env 로 넘긴다"


def pinned(name, uses):
    # ./ 는 같은 커밋의 파일이라 이미 고정돼 있다
    if not uses.startswith("./") and not re.search(r"@[0-9a-f]{40}$", uses):
        yield f"{name}: {uses} 를 커밋 SHA 40자로 고정한다"


def main():
    files = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix in {".yml", ".yaml"})
    if not files:
        sys.exit("검사할 파일이 없습니다")
    problems = [f"{p.name}: {m}" for p in files for m in check(p)]
    print("\n".join(problems) or f"{len(files)}개 파일이 모두 규칙을 지킵니다")
    sys.exit(bool(problems))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
