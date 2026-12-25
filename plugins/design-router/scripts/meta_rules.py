"""source id의 규칙과 meta.yaml의 검증. 파일을 읽거나 쓰지 않는다.

단독 실행용이 아니며 PEP 723 헤더가 없다.
"""

import re
from pathlib import Path

REQUIRED = ("id", "url", "include")
SOURCE_ID = re.compile(r"[A-Za-z0-9-]+/(?!\.{1,2}\Z)[A-Za-z0-9_.-]+")


URL_CREDENTIAL_RE = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://)([^/@]+)@")
URL_PASSWORD_RE = re.compile(r"([^:/ \t@]+):([^/ \t@]+)@")

SCP_GIT_URL_RE = re.compile(r"([^/ \t@]+)@([^/:\s]+):")

def id_key(value: str) -> str:
    """source와 스킬 id의 비교용 표기다. GitHub의 owner/repo는 대소문자를 구분하지 않으므로 소문자로 맞춘다."""
    return value.lower()


def is_source_id(value) -> bool:
    """<owner>/<repo> 형식의 source id인지 본다. clone 경로로 쓰므로 데이터 폴더를 벗어나는 값은 거짓이다."""
    return isinstance(value, str) and SOURCE_ID.fullmatch(value) is not None


def has_url_credentials(text: str) -> bool:
    """Git URL에 직접 입력한 인증 정보나 query, fragment가 있는지 본다."""
    if "?" in text or "#" in text:
        return True
    match = URL_CREDENTIAL_RE.search(text)
    if match is not None:
        userinfo = match.group(2)
        scheme = match.group(1).split(":", 1)[0].lower()
        if any(char.isspace() for char in userinfo) or scheme != "ssh" or ":" in userinfo:
            return True
    if URL_PASSWORD_RE.search(text):
        return True
    scp = SCP_GIT_URL_RE.search(text)
    return scp is not None and (":" in scp.group(1) or any(char.isspace() for char in scp.group(1)))


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _glob_problem(value) -> str | None:
    if not isinstance(value, list):
        return "glob 문자열의 목록이어야 함"
    for item in value:
        if not _is_text(item):
            return "목록의 항목은 비어 있지 않은 문자열이어야 함"
        if item.startswith("/") or ".." in item.split("/"):
            return "저장소 루트 기준 상대 경로여야 하며 .. 구간을 쓸 수 없음"
    return None


def _search_aliases_problem(value) -> str | None:
    if not isinstance(value, dict):
        return "SKILL.md 상대 경로에서 검색어 목록으로 가는 매핑이어야 함"
    for path, aliases in value.items():
        parts = path.split("/") if isinstance(path, str) else []
        if (not parts or "\\" in path or path.startswith("/") or parts[-1] != "SKILL.md"
                or any(part in ("", ".", "..") for part in parts)):
            return "SKILL.md 상대 경로에서 검색어 목록으로 가는 매핑이어야 함"
        if not isinstance(aliases, list) or not aliases or any(not _is_text(alias) for alias in aliases):
            return "각 SKILL.md의 검색어는 비어 있지 않은 문자열 목록이어야 함"
    return None


def _field_problem(field: str, value) -> str | None:
    """source 항목의 필드 하나가 어긴 규칙을 <이유> 문구로 돌려준다. 올바르거나 규칙이 없는 필드는 None이다."""
    if field == "id":
        return None if is_source_id(value) else (
            "<owner>/<repo> 형식의 문자열이어야 함 (owner는 영문, 숫자, -, repo는 영문, 숫자, _, ., -)")
    if field in ("url", "branch"):
        if not _is_text(value):
            return "비어 있지 않은 문자열이어야 함"
        if field == "url" and has_url_credentials(value):
            return "URL에 사용자 이름, 암호, 토큰, query나 fragment를 넣을 수 없음. Git credential helper를 사용해야 함"
        return None
    if field == "include" and value == []:
        return "비어 있지 않은 목록이어야 함"
    if field in ("include", "exclude"):
        return _glob_problem(value)
    if field == "category":
        return None if isinstance(value, str) else "문자열이어야 함"
    if field == "search_aliases":
        return _search_aliases_problem(value)
    if field == "category_from_path":
        return None if _is_int(value) and value >= 0 else "0 이상의 정수여야 함"
    if field == "priority":
        return None if _is_int(value) else "정수여야 함"
    return None


def _groups_problem(groups) -> str | None:
    if not isinstance(groups, dict):
        return "그룹 이름에서 분야 목록으로 가는 매핑이어야 함"
    for group_no, (name, categories) in enumerate(groups.items(), 1):
        if not isinstance(name, str):
            return f"category_groups {group_no}번째 그룹 이름은 문자열이어야 함"
        if not isinstance(categories, list) or not categories or not all(isinstance(c, str) for c in categories):
            return f"category_groups {group_no}번째 값은 비어 있지 않은 문자열 목록이어야 함"
    return None


def _sources_problem(sources, path: Path) -> str | None:
    if not isinstance(sources, list):
        return f"meta.yaml 의 sources 가 목록이 아님 ({path})"
    first = {}
    for n, src in enumerate(sources, 1):
        if not isinstance(src, dict):
            return f"meta.yaml 의 sources {n}번째 항목이 매핑이 아님 ({path})"
        for field in REQUIRED:
            if src.get(field) is None:
                return f"meta.yaml 의 sources {n}번째 항목에 필수 필드 {field} 없음 ({path})"
        for field, value in src.items():
            reason = None if value is None else _field_problem(field, value)
            if reason:
                return f"meta.yaml 의 sources {n}번째 항목의 {field} 형식이 잘못됨 ({path}): {reason}"
            if field == "id" and first.setdefault(id_key(value), n) != n:
                return f"meta.yaml 의 sources {first[id_key(value)]}번째와 {n}번째 항목의 id 가 같음 ({path}): {value}"
    return None


def meta_problem(meta, path: Path) -> str | None:
    """YAML로 해석한 meta.yaml 전체를 확인해 처음 찾은 문제 하나를 돌려준다. 문제가 없으면 None이다.

    meta는 yaml.safe_load의 결과를 그대로 넘긴다(빈 파일의 None도 된다). path는 문구에 적을 meta.yaml 경로다.
    돌려주는 문구는 "error: " 앞머리와 줄바꿈이 없는 한 줄이다.

    문서에 적힌 순서로 확인한다. 최상위 키는 적힌 순서, sources는 항목 순서다. 한 항목 안에서는 필수 필드
    (id, url, include)가 있는지를 먼저 보고, 그다음 필드를 적힌 순서로 본다. 그래서 앞 항목의 형식 오류가 뒤 항목의
    필수 필드 누락보다 먼저 나온다. id 중복은 뒤에 온 항목의 id를 볼 때 찾는다.

    sync.py가 쓰던 문구(최상위와 sources의 종류, 항목의 종류, 필수 필드 누락)도 같은 글자로 돌려주므로 부르는 쪽은
    따로 확인하지 않아도 된다. 값이 null인 필수 필드는 없는 것이고, 값이 null인 선택 필드, sources,
    category_groups는 적지 않은 것과 같다. 규칙이 없는 다른 키는 확인하지 않는다.
    """
    if not isinstance(meta, dict):
        return f"meta.yaml 의 최상위가 매핑이 아님 ({path})"
    for key, value in meta.items():
        if value is None:
            continue
        if key == "sources":
            # {}, "", 0, false도 빈 목록으로 읽던 sync의 동작을 유지한다.
            problem = _sources_problem(value, path) if value else None
        elif key == "category_groups":
            reason = _groups_problem(value)
            problem = f"meta.yaml 의 category_groups 형식이 잘못됨 ({path}): {reason}" if reason else None
        else:
            problem = None
        if problem:
            return problem
    return None
