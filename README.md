# .github

wanu-lab org 프로필과 공용 이슈/PR 템플릿, 그리고 여러 레포가 같이 쓰는 검사.

**이 레포는 누구나 본다.** 비밀값, 내부 주소, 비공개 레포의 내용을 넣지 않는다.

## 같이 쓰는 검사

| 파일 | 하는 일 | 검사 이름 |
|---|---|---|
| `secret-scan.yml` | 커밋 기록 전체에서 비밀값을 찾는다. UTF-16 파일도 본다 | `<job> / gitleaks` |
| `node-ci.yml` | 설치 → lint → 형식 → 타입 → 테스트 → build | `<job> / node` |
| `python-ci.yml` | ruff 형식 → ruff lint → pytest | `<job> / python` |
| `self-test.yml` | 위 세 파일을 검사한다. 다른 레포에서 부르지 않는다 | |

### 부르는 방법

쓰는 레포의 `.github/workflows/ci.yml`:

```yaml
name: ci
on:
  pull_request:
permissions:
  contents: read
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  secrets:
    uses: wanu-lab/.github/.github/workflows/secret-scan.yml@<커밋 SHA 40자> # v1.0.0
  node:
    uses: wanu-lab/.github/.github/workflows/node-ci.yml@<커밋 SHA 40자> # v1.0.0
    with:
      format: false
```

- SHA 는 [Releases](https://github.com/wanu-lab/.github/releases) 에서 버전의 커밋을 눌러 주소에서 복사한다. 태그 이름만 적지 않는다.
- 비공개 레포는 main 을 보호할 수 없으므로 `push: branches: [main]` 도 넣는다.
- 필수 검사로 정할 때는 표의 검사 이름을 쓴다. job 이름을 바꾸면 검사 이름도 바뀐다.

### 입력값

`node-ci.yml`

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `node-version` | `"24"` | |
| `working-directory` | `.` | `package.json` 이 있는 폴더 |
| `lint` `format` `test` `build` | `true` | `npm run lint`, `format:check`, `test`, `build`. 없는 것은 `false` 로 끈다 |
| `typecheck` | `true` | `tsc --noEmit` |
| `mongodb` | `false` | 빈 MongoDB 를 띄우고 build 에 `MONGODB_URI`, `MONGODB_DB` 를 준다 |

`python-ci.yml`

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `python-version` | `"3.13"` | |
| `working-directory` | `.` | |
| `format` `lint` `test` | `true` | 없는 것은 `false` 로 끈다 |
| `ruff-select` | 비움 | 볼 규칙만 고른다. 예: `E9,F63,F7,F82` 는 문법 오류와 없는 이름만 |
| `requirements` | `requirements.txt` | pytest 와 필요한 패키지를 적은 파일 |

`secret-scan.yml` 은 입력값이 없다. 레포에 `.gitleaks.toml` 이 있으면 그 규칙을 쓴다. `.gitleaks.toml` 이나 `.gitleaksignore` 를 바꾸는 PR 에는 경고가 붙는다. **그 PR 은 초록색이어도 내용을 사람이 본다.** `.gitleaks.toml` 의 `useDefault = true` 는 지우지 않는다. 지우면 기본 규칙이 모두 빠지는데도 초록색이다.

### 초록색이지만 보지 않은 것

- **비밀값:** `node_modules`, lock 파일, 그림, `.pdf` `.docx` `.xlsx` `.exe` `.bin`, 압축 파일의 안. BOM(파일 맨 앞의 표시) 없이 저장한 UTF-16.
- **Node.js:** 테스트 파일이 0개인 `node --test`. `tsconfig.json` 이 `"files": []` 와 `references` 만 있을 때의 타입(Vite 의 기본 틀). 이때는 `typecheck: false` 로 두고 `build` 에서 `tsc -b` 를 돌린다.
- **Python:** `.py` 파일이 0개일 때, 모든 테스트가 skip 일 때.

처음 붙인 뒤 일부러 틀린 PR 을 한 번 만들어 빨간색이 되는지 본다.

### 진짜 비밀값이 아닌데 빨간색일 때

1. 진짜면 먼저 그 열쇠를 못 쓰게 하고 새로 만든다. 지우는 커밋만으로는 기록에 남는다.
2. 진짜가 아니면 검사 기록의 `Fingerprint:` 줄에 있는 값을 레포의 `.gitleaksignore` 에 한 줄씩 적는다. merge 된 것은 두 줄 나온다.

## 고치는 방법

1. 브랜치에서 고치고 PR 을 만든다. `self-test` 가 모두 초록색이어야 한다.
2. merge 한 뒤 새 버전 태그를 만든다. **이미 만든 태그는 옮기지 않는다.**
3. 쓰는 레포는 Dependabot 이 한 달에 한 번 만드는 PR 로 새 버전을 받는다.

되돌릴 때는 쓰는 레포의 SHA 를 이전 버전의 것으로 바꾼다.

Dependabot 은 `uses:` 줄만 올린다. gitleaks, actionlint, ruff, MongoDB 의 버전과 해시는 손으로 함께 바꾼다.

노트북에서 시험할 때는 가상 환경에서 한다. 시험이 `pip install` 을 하기 때문이다.

```bash
python -m venv .venv
. .venv/bin/activate          # Windows 의 Git Bash 에서는 . .venv/Scripts/activate
pip install pyyaml==6.0.3
python ci/test_cases.py
```

처음에 Linux 용 도구를 내려받는다. 다른 OS 에서는 gitleaks 와 ruff 를 PATH 에 두고 `CI_TEST_SKIP_TOOLS=1` 을 준다.
