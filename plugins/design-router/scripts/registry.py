"""데이터 폴더의 목록을 읽고 배포 사본, 사용자 목록, 설정을 합친 등록 목록을 제공한다."""

import os
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import yaml

from common import parse_yaml, redact_url_credentials, warn, yaml_error_summary
from data_folder_state import DIST_DIR, GENERATED_FILES, locked_home, read_generated
from meta_rules import id_key, is_source_id
from overrides import Overrides, Settings, no_settings, parse_overrides, resolve_overrides

LIST_FILES = ("meta.yaml", "index.yaml", "routes.yaml")
OVERRIDES_FILE = "overrides.yaml"
class ListError(Exception):
    """목록 파일 하나를 읽을 수 없다. 읽으려던 경로와 데이터 폴더 모드를 담는다."""

    def __init__(self, path: Path, mode: str, detail: str):
        super().__init__(f"{path} 을 읽을 수 없습니다 ({redact_url_credentials(detail)})")
        self.path, self.mode = path, mode
class Registry(NamedTuple):
    mode: str  # "author" 또는 "user"
    meta: dict  # 그룹 대응과 source 주소를 읽는 meta. 사용자 모드에서는 배포 사본의 meta다.
    sources: list  # [(목록 종류, index source)]. 목록 종류는 "distributed" 또는 "local"이다.
    routes: list  # [(목록 종류, routes 항목)]
    overrides: Overrides  # 사용자 설정. 작성자 모드이거나 설정 파일이 없으면 빈 값이다.
    disabled: frozenset  # 꺼진 등록 스킬의 id_key. source를 꺼서 꺼진 스킬도 든다. 꺼진 스킬을 뺀 목록에도 남는다.


@lru_cache(maxsize=None)
def _warn_once(message: str) -> None:
    """목록을 여러 번 읽는 명령에서도 같은 안내를 한 번만 쓴다."""
    warn(message)
def _list_texts(folder: Path, recover: bool) -> dict[str, str | Exception | None] | Exception:
    """목록 세 파일의 원문을 읽는다. 읽지 못한 이유는 _parse_list가 파일 순서대로 알리도록 값으로 담는다."""
    try:
        texts = read_generated(folder, GENERATED_FILES, recover)
    except (OSError, ValueError) as e:
        return e
    try:
        texts["meta.yaml"] = (folder / "meta.yaml").read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        texts["meta.yaml"] = e
    return texts
def _parse_list(folder: Path, mode: str, texts) -> tuple[dict, dict, dict]:
    if isinstance(texts, Exception):
        path = Path(texts.filename) if isinstance(texts, OSError) and texts.filename else folder / "index.yaml"
        raise ListError(path, mode, f"{type(texts).__name__}: {texts}") from texts
    loaded = []
    for name in LIST_FILES:
        path, text = folder / name, texts[name]
        try:
            if isinstance(text, Exception):
                raise text
            if text is None:
                raise FileNotFoundError(path)
            data = parse_yaml(text)
        except OSError as e:
            raise ListError(path, mode, f"{type(e).__name__}: {e}") from e
        except (ValueError, yaml.YAMLError) as e:
            raise ListError(path, mode, yaml_error_summary(e)) from e
        if not isinstance(data, dict):
            raise ListError(path, mode, "최상위가 매핑이 아님")
        loaded.append(data)
    return loaded[0], loaded[1], loaded[2]
def read_list(folder: Path, mode: str, recover: bool = True) -> tuple[dict, dict, dict]:
    """목록 폴더(데이터 폴더나 그 안의 .distributed)의 meta, index, routes를 해석해 돌려준다.

    세 파일은 한 잠금 안에서 읽는다. 읽을 수 없는 첫 파일의 경로와 mode를 담은 ListError를 낸다. mode는 오류에 담을
    값일 뿐 동작을 바꾸지 않는다. recover=False의 조건은 read_generated()와 같다.
    """
    with locked_home(folder.parent if folder.name == DIST_DIR else folder, recover):
        texts = _list_texts(folder, recover)
    return _parse_list(folder, mode, texts)
def read_overrides(home: Path, mode: str | None) -> Settings:
    """사용자 모드 데이터 폴더의 overrides.yaml을 읽는다. 예외를 내지 않는다.

    작성자 모드이면 파일을 열지 않는다. 작성자 모드이거나 파일이 없으면 빈 설정이다. 파일을 읽을 수 없거나 형식이
    틀리면 problem에 이유를 담은 빈 설정을 돌려주고, stderr에 warn: 한 줄을 프로세스마다 한 번만 쓴다.
    등록 목록 없이 usage_log나 problem만 필요할 때 부른다. 등록 목록을 읽는 쪽은 Registry.overrides를 쓴다.
    """
    path = home / OVERRIDES_FILE
    if mode != "user" or not os.path.lexists(path):
        return no_settings()
    try:
        settings = parse_overrides(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        settings = no_settings(f"파일을 읽을 수 없음 ({type(e).__name__}: {getattr(e, 'strerror', None) or e})")
    if settings.problem:
        _warn_once(f"warn: {OVERRIDES_FILE} 을 적용하지 않음 ({path}): {settings.problem}")
    return settings
def load_registry(home: Path, *, include_disabled: bool = False, recover: bool = True) -> Registry:
    """데이터 폴더의 목록을 모드에 맞게 합치고 사용자 설정을 적용해 돌려준다.

    사용자 모드에서는 배포 사본 뒤에 사용자 목록을 잇는다. 같은 source나 스킬 id는 앞의 것만 남긴다.
    id는 대소문자를 무시하고 비교한다. routes 항목은 남은 source의 스킬만 남긴다.
    id가 source id의 규칙(meta_rules.is_source_id)에 맞지 않는 source는 스킬과 함께 빼고 stderr에 warn: 한 줄을 쓴다.
    모드 판정과 모든 목록 파일의 읽기는 한 잠금 안에서 한다. 읽을 수 없는 파일이 있으면 ListError를 낸다.
    recover=False의 조건은 read_generated()와 같다.

    사용자 모드에서는 overrides.yaml을 적용한다(read_overrides). 파일은 바꾸지 않고 돌려주는 값만 바뀐다.
    - 우선순위: 설정에 있는 source의 priority, 스킬과 그 routes 항목의 priority를 설정 값으로 대신한다. 스킬 지정이
      source 지정보다 먼저다. sources[]의 모든 스킬에는 적용할 우선순위를 담은 priority 키를 더한다(index.yaml에는
      없는 키이며, 설정이 없으면 source의 priority와 같다). 스킬 하나의 우선순위는 source가 아니라 이 키에서 읽는다.
    - 끄기: 기본은 drop_disabled()로 꺼진 스킬을 뺀 목록이다. include_disabled=True이면 꺼진 스킬도 남긴다. 어느
      쪽이든 disabled에 꺼진 스킬의 id_key가 들어 있다. 두 목록이 모두 필요하면 include_disabled=True로 한 번 읽고
      그 결과를 drop_disabled()에 넘긴다.
    """
    with locked_home(home, recover) as mode:
        lists = [("distributed", home / DIST_DIR), ("local", home)] if mode == "user" else [("distributed", home)]
        texts = [_list_texts(folder, recover) for _, folder in lists]
    meta, sources, routes = {}, [], []
    seen_sources, seen_skills, seen_routes = set(), set(), set()
    for (registry, folder), found in zip(lists, texts):
        list_meta, index, list_routes = _parse_list(folder, mode, found)
        if registry == "distributed":
            meta = list_meta
        kept = []
        for source_no, src in enumerate(index.get("sources") or [], 1):
            value = src.get("id")
            if not is_source_id(value):
                _warn_once(f"warn: {folder / 'index.yaml'}: sources {source_no}번째 항목의 id 형식이 잘못되어 제외")
                continue
            source_id = id_key(value)
            if source_id in seen_sources:
                continue
            seen_sources.add(source_id)
            skills = []
            for sk in src.get("skills") or []:
                skill_id = id_key(str(sk.get("id")))
                if skill_id not in seen_skills:
                    seen_skills.add(skill_id)
                    skills.append(sk)
            kept.append({**src, "skills": skills})
        sources += [(registry, s) for s in kept]
        ids = {id_key(str(sk.get("id"))) for s in kept for sk in s.get("skills") or []}
        for route in list_routes.get("skills") or []:
            route_id = id_key(str(route.get("id")))
            if route_id not in seen_routes and route_id in ids:
                seen_routes.add(route_id)
                routes.append((registry, route))
    overrides = resolve_overrides(read_overrides(home, mode), [s["id"] for _, s in sources], seen_skills)
    reg = _apply_overrides(Registry(mode, meta, sources, routes, overrides, frozenset()))
    return reg if include_disabled else drop_disabled(reg)
def _apply_overrides(reg: Registry) -> Registry:
    """우선순위를 바꾸고 꺼진 스킬을 표시한다. 스킬은 아직 빼지 않는다."""
    priority = {id_key(i): value for i, value in reg.overrides.priority.items()}
    off_sources = {id_key(i) for i in reg.overrides.disabled_sources}
    off_skills = {id_key(i) for i in reg.overrides.disabled_skills}
    sources, changed, disabled = [], {}, set()
    for registry, src in reg.sources:
        source_id = id_key(src["id"])
        if source_id in priority:
            src = {**src, "priority": priority[source_id]}
        skills = []
        for sk in src["skills"]:
            key = id_key(str(sk.get("id")))
            value = priority.get(key, src.get("priority", 0))
            skills.append({**sk, "priority": value})
            if key in priority or source_id in priority:
                changed[key] = value
            if source_id in off_sources or key in off_skills:
                disabled.add(key)
        sources.append((registry, {**src, "skills": skills}))
    routes = []
    for registry, route in reg.routes:
        key = id_key(str(route.get("id")))
        routes.append((registry, {**route, "priority": changed[key]} if key in changed else route))
    return reg._replace(sources=sources, routes=routes, disabled=frozenset(disabled))
def drop_disabled(reg: Registry) -> Registry:
    """load_registry()가 돌려준 목록에서 꺼진 스킬을 뺀 새 목록을 돌려준다. 받은 값은 바꾸지 않는다.

    꺼진 source는 항목째 빼고, 꺼진 스킬은 sources[]의 skills, routes, 남은 스킬의 see_also에서 뺀다. overrides와
    disabled는 그대로 남긴다.
    """
    def on(value) -> bool:
        return id_key(str(value)) not in reg.disabled

    def kept(sk: dict) -> dict:
        return {**sk, "see_also": [i for i in sk["see_also"] if on(i)]} if sk.get("see_also") else sk

    off_sources = {id_key(i) for i in reg.overrides.disabled_sources}
    sources = [(registry, {**src, "skills": [kept(sk) for sk in src["skills"] if on(sk.get("id"))]})
               for registry, src in reg.sources if id_key(src["id"]) not in off_sources]
    return reg._replace(sources=sources, routes=[(registry, r) for registry, r in reg.routes if on(r.get("id"))])
