"""사용자 설정 overrides.yaml의 해석과 대상 id의 분류. 파일을 읽거나 쓰지 않는다.

파일을 읽고 등록 목록에 적용하는 일은 registry.py의 read_overrides()와 load_registry()가 한다.
단독 실행용이 아니며 PEP 723 헤더가 없다.
"""

from typing import NamedTuple

import yaml

from common import yaml_error_summary
from meta_rules import id_key


class Settings(NamedTuple):
    """설정 파일에 적힌 값. 파일이 없거나 문제가 있으면 앞의 세 값은 빈 값이다."""

    disable: list[str]  # 끈 id. 적힌 표기와 순서 그대로이며, 대소문자만 다른 같은 id는 처음 것만 남긴다.
    priority: dict[str, int]  # id: 우선순위. 대소문자만 다른 같은 id는 파일에서 뒤에 온 것만 남긴다.
    usage_log: bool
    problem: str | None  # 설정 전체를 적용하지 않은 이유(<이유>, 한 줄). 문제가 없으면 None이다.


class Overrides(NamedTuple):
    """등록 목록에 맞추어 본 설정. 설정이 없거나 적용하지 않았으면 problem을 뺀 값이 모두 빈 값이다."""

    disabled_sources: list[str]  # disable 가운데 등록된 source의 id
    disabled_skills: list[str]  # disable의 나머지. 등록 목록에 없는 id도 여기에 든다.
    priority: dict[str, int]  # Settings.priority와 같다. source id와 스킬 id가 섞여 있다.
    usage_log: bool
    problem: str | None  # Settings.problem과 같다.
    unknown: list[str]  # disable과 priority에 적혔지만 등록 목록에 source로도 스킬로도 없는 id


def no_settings(problem: str | None = None) -> Settings:
    """설정이 없는 상태다. 적용하지 않은 이유가 있으면 problem에 담는다."""
    return Settings([], {}, False, problem)


def parse_overrides(text: str) -> Settings:
    """overrides.yaml의 원문을 해석한다. 형식이 틀리면 예외 없이 problem만 채운 빈 설정을 돌려준다.

    disable, priority, usage_log의 값이 null이면 적지 않은 것과 같다. 다른 키는 확인하지 않는다.
    """
    try:
        data = yaml.safe_load(text)
    except (ValueError, yaml.YAMLError) as e:
        return no_settings(f"YAML 로 해석할 수 없음 ({yaml_error_summary(e)})")
    except Exception as e:  # PyYAML은 잘못된 태그 값이나 깊은 중첩에서 KeyError, RecursionError 등도 낸다.
        return no_settings(f"YAML 로 해석할 수 없음 ({type(e).__name__})")
    if not isinstance(data, dict):
        return no_settings("최상위가 매핑이 아님")
    if type(data.get("version")) is not int or data["version"] != 1:
        return no_settings("version 이 1이 아님")
    disable = [] if data.get("disable") is None else data["disable"]
    if not isinstance(disable, list) or not all(isinstance(i, str) for i in disable):
        return no_settings("disable 이 문자열 목록이 아님")
    priority = {} if data.get("priority") is None else data["priority"]
    # bool은 int의 하위 형이므로 type으로 가른다.
    if not isinstance(priority, dict) or not all(isinstance(k, str) and type(v) is int for k, v in priority.items()):
        return no_settings("priority 가 문자열에서 정수로 가는 매핑이 아님")
    usage_log = False if data.get("usage_log") is None else data["usage_log"]
    if not isinstance(usage_log, bool):
        return no_settings("usage_log 가 불리언이 아님")
    last = {id_key(i): i for i in priority}
    return Settings(_unique(disable), {i: v for i, v in priority.items() if last[id_key(i)] == i}, usage_log, None)


def resolve_overrides(settings: Settings, source_ids, skill_ids) -> Overrides:
    """설정의 id를 등록된 source id와 스킬 id에 맞추어 나눈다. id는 대소문자를 무시하고 비교한다.

    load_registry()가 이 함수를 부르므로 등록 목록을 읽는 쪽은 Registry.overrides를 쓴다. 목록 일부를 읽지 못해도
    현황을 내는 쪽만 읽은 만큼의 id를 넘겨 직접 부른다.
    """
    sources = {id_key(i) for i in source_ids}
    known = sources | {id_key(i) for i in skill_ids}
    return Overrides(
        disabled_sources=[i for i in settings.disable if id_key(i) in sources],
        disabled_skills=[i for i in settings.disable if id_key(i) not in sources],
        priority=settings.priority, usage_log=settings.usage_log, problem=settings.problem,
        unknown=[i for i in _unique([*settings.disable, *settings.priority]) if id_key(i) not in known])


def _unique(ids) -> list[str]:
    first = {}
    for i in ids:
        first.setdefault(id_key(i), i)
    return list(first.values())
