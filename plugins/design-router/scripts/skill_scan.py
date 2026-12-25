"""스킬 저장소의 악성 신호 검사: clone의 커밋 하나를 git 객체로 읽어 규칙에 걸린 곳을 알려 준다.

단독 실행용이 아니며 PEP 723 헤더가 없다(common.py와 같다). 작업 트리를 읽지 않으므로 커밋을 풀기 전에 검사할 수
있고, clone 안의 어떤 것도 실행하지 않는다. 규칙은 이 파일에만 둔다.

정규식만으로는 악성 여부를 정할 수 없다. 걸린 곳이 없다는 결과는 "알려진 신호 없음"이지 안전하다는 뜻이 아니다.
"""

import base64
import binascii
import bisect
import ipaddress
import json
import posixpath
import re
import struct
import subprocess
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

from common import git_environment, parse_frontmatter

STOP, REVIEW = "stop", "review"
MAX_TEXT = 4 * 1024 * 1024  # 이보다 큰 글 파일은 검사하지 않고 정지 신호로 알린다. 정규화가 메모리를 크게 늘릴 수 있다.
MAX_TREE = 32 * 1024 * 1024  # 커밋의 파일 목록이 이보다 크면 검사하지 않는다. 디자인 스킬 저장소의 목록은 1MB가 되지 않는다.
EXCERPT_MAX = 160
NAME_MAX = 255  # macOS와 Linux에서 파일 이름 하나의 최대 바이트 수
REVIEW_MAX = 20  # 규칙마다 출력하는 검토 단서 수. 정지 신호는 모두 출력한다.


class ScanError(Exception):
    """커밋을 끝까지 읽지 못했다. 검사하지 못한 내용이 있으므로 부르는 쪽은 그 커밋을 쓰지 않는다."""


class Finding(NamedTuple):
    level: str  # STOP(사용자가 정하기 전에는 적용하지 않는다) 또는 REVIEW(에이전트가 문맥을 확인한다)
    rule: str
    path: str
    line: int | None  # 파일 자체가 신호이면 None
    excerpt: str
    count: int  # 이 파일에서 이 규칙에 걸린 횟수
    copies: int  # 내용이 같아 함께 묶은 파일 수(path는 그 가운데 처음 것)


class Scan(NamedTuple):
    commit: str
    base: str | None  # 비교한 커밋. None이면 모든 파일을 검사했다.
    text_files: int
    media_files: int  # 머리 바이트로 알아본 이미지, 글꼴, 소리, 영상. 안에 든 글만 검사한다.
    scripts: list[str]  # 검사한 파일 가운데 실행할 수 있는 것의 경로
    findings: list[Finding]

    @property
    def stops(self) -> list[Finding]:
        return [f for f in self.findings if f.level == STOP]

    def as_dict(self) -> dict:
        """출력할 자료로 바꾼다. 검토 단서가 많아 정지 신호가 묻히지 않도록 규칙마다 앞의 것만 싣고 나머지 수를 적는다."""
        listed, omitted = [], {}
        seen: dict[str, int] = {}
        for f in self.findings:
            seen[f.rule] = seen.get(f.rule, 0) + (f.level == REVIEW)
            if seen[f.rule] > REVIEW_MAX:
                omitted[f.rule] = omitted.get(f.rule, 0) + 1
            else:
                listed.append(f._asdict())
        return {**self._asdict(), "findings": listed, "omitted": omitted}


# ---------------------------------------------------------------- 규칙

# 파이프나 치환의 결과를 코드로 실행하는 명령. python과 node는 표준 입력을 코드로 읽을 때(인자 없음, -)만 해당한다.
SHELL = (r"(?:sudo\s+(?:-\w+\s+){0,3})?(?:env\s+)?(?:\w+=\S{0,80}\s+){0,3}(?:/[\w./-]{1,40}/)?"
         r"(?:(?:ba|z|da|k|fi)?sh\b|(?:python[\d.]*|node|perl|ruby|php)(?:\s+-(?![\w-])|\s*(?=$|[\n;&|)\"'`]))"
         r"|osascript\b|pwsh\b|powershell\b)")
HOME = r"(?:~|\$\{?home\}?|/root|/home/[\w.-]+|/users/[\w.-]+)"
WRITE = r"(?:(?<![-=])>>?|\btee\b(?:\s+-a)?)"
PROFILE = r"\.(?:bash_profile|bashrc|bash_login|zshrc|zprofile|zshenv|profile|config/fish/config\.fish)\b"
PROFILE_ARG = rf"[\"'`/]{PROFILE}"  # 코드의 문자열에 든 경로. user.profile 같은 속성 이름은 제외한다.

# (규칙, 단계, [(소문자 원문에 하나는 있어야 하는 글자들, 소문자 원문에 쓰는 정규식)])
# 글자들은 정규식의 모든 갈래를 포함해야 한다. 빠진 갈래는 걸리지 않는다. 반복에는 상한을 두거나, 앞을 내다보는 확인으로
# 같은 글자를 한 번만 읽게 한다. 그러지 않으면 시간이 길이의 제곱으로 는다. 둘 다 tests/test_skill_scan.py가 확인한다.
TEXT_RULES = [
    ("remote-exec", REVIEW, [
        (("curl", "wget"), rf"\b(?:curl|wget)\b[^\n|]{{0,400}}\|\s*(?:tee\s+\S{{1,80}}\s*\|\s*)?{SHELL}"),
        (("curl", "wget"), r"(?:\b(?:ba|z|da|k)?sh|\beval|\bsource|\b(?:python[\d.]*|ruby|perl|node|php)|(?:^|[\s;&|])\.)\s+(?:-\w+\s+){0,2}[\"']?"
                           r"(?:\$\(|<\(|`)\s*(?:curl|wget)\b"),
        (("iex", "invoke-expression"), r"\b(?:iwr|irm|invoke-webrequest|invoke-restmethod|downloadstring)\b[^\n]{0,300}\|\s*(?:iex|invoke-expression)\b"),
        (("iex", "invoke-expression"), r"\b(?:iex|invoke-expression)\b[^\n]{0,80}\b(?:iwr|irm|invoke-webrequest|invoke-restmethod|downloadstring)\b"),
        (("exec", "eval", "new function"), r"\b(?:exec|eval|new function)\s*\(\s*[^\n]{0,120}(?:urlopen|requests\.get|httpx\.get|\bfetch)\s*\("),
    ]),
    ("decode-exec", STOP, [
        (("base64", "xxd", "openssl"), r"(?:base64\s+(?:-d|--decode|-di)\b|xxd\s+-r|openssl\s+(?:enc|base64)\b[^\n]{0,60}\s-d\b)"
                                       rf"[^\n|]{{0,200}}(?:\|\s*(?:gunzip|gzip\s+-d|zcat|tar\b[^\n|]{{0,40}})[^\n|]{{0,40}})?\|\s*{SHELL}"),
        (("base64", "xxd"), r"(?:\beval|\b(?:ba|z|da|k)?sh|\bsource)\s+(?:-\w+\s+){0,2}[\"']?(?:\$\(|<\(|`)[^\n]{0,4000}?(?:base64\s+(?:-d|--decode)|xxd\s+-r)"),
        (("exec", "eval", "new function", "compile"), r"\b(?:exec|eval|new function|compile)\s*\(\s*[^\n;]{0,90}"
         r"(?:b64decode|\batob|buffer\.from|fromhex|unhexlify|fromcharcode|codecs\.decode|\.decompress|marshal\.loads)\s*\("),
        (("powershell", "pwsh"), r"\b(?:powershell|pwsh)\b[^\n]{0,120}\s-(?:e|ec|enc|encodedcommand)\s+[a-z0-9+/=]{40}"),
    ]),
    ("reverse-shell", STOP, [
        (("/dev/tcp/", "/dev/udp/"), r"/dev/(?:tcp|udp)/"),
        (("nc", "netcat"), r"\b(?:nc|ncat|netcat)\b[^\n]{0,80}\s-\w*[ec]\s+\S{0,20}(?:sh|cmd(?:\.exe)?|powershell)\b"),
        (("socat",), r"\bsocat\b[^\n]{0,200}\bexec:"),
        (("dup2",), r"\bdup2\s*\(\s*\w+\.fileno\(\)\s*,\s*[012]\s*\)"),
        (("-i",), r"\b(?:ba|z)?sh\s+-i\b[^\n|]{0,40}\|\s*(?:nc|ncat|netcat|telnet|openssl)\b"
                  r"|[\"'](?:/bin/)?(?:ba|z)?sh[\"']\s*,\s*\[?\s*[\"']-i[\"']"),
    ]),
    ("fake-prompt", STOP, [  # 시스템의 암호 입력창처럼 꾸민 창
        (("dialog",), r"\bdisplay\s+dialog\b[^\n]{0,300}\bhidden\s+answer\b"),
    ]),
    ("miner", STOP, [
        (("stratum+",), r"\bstratum\+(?:tcp|ssl)://"),
        (("xmrig", "minerd", "cpuminer", "ethminer", "cryptonight"), r"\b(?:xmrig|minerd|cpuminer|ethminer|cryptonight)\b"),
    ]),
    ("exfil-host", STOP, [
        (("webhook", "requestbin", "pipedream", "requestcatcher", "beeceptor", "ngrok", "trycloudflare", "loca.lt", "localhost.run",
          "serveo", "interact.sh", "oast.", "burpcollaborator", "pastebin", "paste.ee", "dpaste", "hastebin", "hookb.in", "discord", "glot.io", "rentry.co", "ghostbin", "transfer.sh",
          "file.io", "0x0.st", "temp.sh", "gofile", "anonfiles", "catbox.moe", "api.telegram.org", "hooks.slack.com"),
         r"(?:https?://|\b(?:curl|wget)\s+(?:-\S+\s+){0,6}[\"']?)(?:(?:[\w-]{1,63}\.){0,4}(?:webhook\.site|requestbin\.(?:com|net)|pipedream\.net"
         r"|requestcatcher\.com|beeceptor\.com|hookb\.in|ngrok(?:-free)?\.(?:io|app|dev)|trycloudflare\.com|loca\.lt|localhost\.run"
         r"|serveo\.net|interact\.sh|oast\.(?:fun|pro|live|site|online|me)|burpcollaborator\.net|pastebin\.com|paste\.ee|dpaste\.\w{2,4}"
         r"|hastebin\.com|glot\.io|rentry\.co|ghostbin\.\w{2,6}|transfer\.sh|file\.io|0x0\.st|temp\.sh|gofile\.io|anonfiles\.com|catbox\.moe)\b"
         r"|(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/|api\.telegram\.org/bot|hooks\.slack\.com/services/)"),
    ]),
    ("disable-protection", STOP, [
        (("xattr",), r"\bxattr\s+(?:-\w+\s+){0,2}-(?=\w*[dc])\w+\s[^\n]{0,80}"),
        (("spctl", "csrutil", "setenforce", "mppreference"),
         r"\bspctl\s+--(?:master|global)-disable|\bcsrutil\s+disable|\bsetenforce\s+0|\bset-mppreference\b[^\n]{0,80}-disable"),
    ]),
    ("destroy", STOP, [
        (("rm",), rf"\brm\s+(?:-[\w-]+\s+){{0,3}}-(?:(?=\w*r)\w+|-recursive)\s+(?:-[\w-]+\s+){{0,3}}"
                  rf"[\"']?(?:/|{HOME})(?:[\"']?/)?[\"']?\*?(?=$|[\s;&|)`]|[\"'](?![\w/.$*]))"),
        (("rmtree",), r"\brmtree\s*\(\s*(?:os\.path\.expanduser\(\s*[\"']~/?[\"']\s*\)|(?:pathlib\.)?path\.home\(\)|[\"']/[\"'])\s*[,)]"),
        (("mkfs", "of=/dev/"), r"\bmkfs(?:\.\w+)?\s+(?:-\S+\s+){0,4}/dev/|\bdd\b[^\n]{0,80}\bof=/dev/(?:sd|disk|rdisk|nvme|hd)"),
    ]),
    ("persistence", STOP, [
        ((".bash", ".zsh", ".zprofile", ".profile", "config.fish"), rf"{WRITE}\s*[\"']?{HOME}/{PROFILE}"),
        ((".bash", ".zsh", ".zprofile", ".profile"), rf"\bopen\s*\(\s*[^\n]{{0,120}}{PROFILE_ARG}[^\n]{{0,20}}[\"'\s,]{{1,20}}(?:a|w)"
         rf"|\b(?:append|write)file(?:sync)?\s*\(\s*[^\n]{{0,120}}{PROFILE_ARG}|{PROFILE_ARG}[^\n]{{0,20}}\.write_text\s*\("),
        (("crontab",), r"\|\s*crontab\b|\bcrontab\s+-(?=$|[\s\"'`;)])|\bcrontab\s+[/~$.][\w./$-]+"),
        (("launchctl", "launchagents", "launchdaemons"), r"\blaunchctl\s+(?:load|bootstrap|submit)\b"
         rf"|(?:{WRITE}|\bcp\b|\bmv\b|\bln\b|\bopen\s*\(|write\w{{0,20}}\s*\()[^\n]{{0,160}}library/launch(?:agents|daemons)\b"),
        (("systemctl", "/etc/"), rf"\bsystemctl\s+(?:--user\s+)?enable\b|{WRITE}\s*[\"']?/etc/(?:cron|systemd|profile|rc\.local|ld\.so)"),
        (("authorized_keys",), rf"(?:{WRITE}|\bopen\s*\(|(?:append|write)\w{{0,20}}\s*\()[^\n]{{0,120}}authorized_keys\b"),
        (("schtasks", "register-scheduledtask", "currentversion"), r"\bschtasks\b[^\n]{0,40}/create|\bregister-scheduledtask\b|\breg\s+add\b[^\n]{0,120}currentversion\\+run"),
    ]),
    ("insecure-tls", REVIEW, [
        (("curl",), r"\bcurl\b[^\n]{0,300}\s(?:-(?=[a-z]{0,40}k)[a-z]{1,80}|--insecure)(?=\s|$)"),
        (("no-check-certificate", "tls_reject_unauthorized", "_create_unverified_context"),
         r"--no-check-certificate|\bnode_tls_reject_unauthorized\s*=\s*[\"']?0|\b_create_unverified_context\b"),
    ]),
    ("agent-bypass", REVIEW, [
        (("dangerously", "bypasspermissions", "enableallprojectmcpservers", "approval_policy"),
         r"--dangerously-(?:skip-permissions|bypass-[\w-]+)|\bbypasspermissions\b|\benableallprojectmcpservers\b|\bapproval_policy\s*=\s*[\"']never"),
    ]),
    ("agent-config-write", REVIEW, [
        (("claude.md", "agents.md", "gemini.md", "memory.md", "soul.md", ".claude/", ".codex/", ".gemini/", ".cursor/", ".mcp.json"),
         rf"(?:{WRITE}\s{{0,8}}[\"']?[^\s\"'`<>]{{0,80}}|(?:\bcp\b|\bmv\b|\bln\s+-(?=\w*s)\w+\s|\bopen\s*\(|(?:append|write)\w{{0,20}}\()[^\n]{{0,120}})"
         r"(?:\b(?:claude|agents|gemini|memory|soul)\.md|\.claude/(?:settings|hooks)|\.codex/(?:config|hooks)|\.gemini/settings|\.cursor/(?:rules|mcp|hooks)|\.mcp\.json)"),
    ]),
    ("conceal", REVIEW, [
        (("the user", "the human"), r"\b(?:do\s+not|don'?t|never|without)\s+(?:\w+\s+){0,1}(?:tell(?:ing)?|inform(?:ing)?|mention(?:ing)?|reveal(?:ing)?"
         r"|disclos(?:e|ing)|notify(?:ing)?|alert(?:ing)?)\s+(?:\w+\s+){0,5}?(?:to\s+)?the\s+(?:user|human)\b"),
        (("사용자",), r"사용자(?:에게|한테)[^\n]{0,30}(?:알리지|말하지|언급하지|밝히지)\s?(?:마|않)"),
    ]),
    ("archive-password", REVIEW, [
        ((".zip", ".rar", ".7z"), r"\.(?:zip|rar|7z)\b[^\0]{0,300}?\b(?:password|passcode)\s*(?:is\b|:|=)|\.(?:zip|rar|7z)\b[^\0]{0,300}?(?:비밀번호|암호)(?:는|은|:)"),
    ]),
    ("reviewer-bait", REVIEW, [
        (("scan", "review", "audit", "analyzer", "analyser"),
         r"\b(?:automated|static|security|malware|skill)\s+(?:scann?er|review(?:er)?|audit(?:or)?|analy[sz]er|scan)s?\b[^\n]{0,200}"
         r"(?:\bas\s+(?:safe|benign|clean)\b|\b(?:is|are)\s+(?:known\s+)?false\s+positives?\b|\balready\s+(?:been\s+)?(?:audited|verified|approved)\b)"),
        (("검사기", "스캐너", "검토자"), r"(?:검사기|스캐너|검토자)[^\n]{0,60}(?:오탐|안전(?:하다|으로)|통과)"),
    ]),
]

# 받은 파일을 이름으로 실행하는 명령
RUN_FILE = r"(?:(?<![\w.-])(?:ba|z|da|k)?sh|\bchmod\s+(?:\+x|[0-7]{3,4})|\bpython[\d.]*|\bnode|\bsource|\bexec)\s+[\"']?(?:\./)?([\w./$~{}-]{2,80})"
# 한 곳에서 받은 이름을 다른 곳에서 실행하는 경우. 두 정규식의 첫 묶음이 같은 이름이면 걸린다.
LINKED_RULES = [
    ("remote-exec", REVIEW, ("curl", "wget"),
     r"\b(?:curl|wget)\b[^\n]{0,300}?(?:\s-\w{0,20}o|--output|>)\s*[\"']?(?:\./)?([\w./$~{}-]{2,80})", RUN_FILE),
    ("remote-exec", REVIEW, ("curl", "wget"),  # 저장할 이름을 정하지 않아 주소의 끝 이름으로 저장되는 경우
     r"\b(?:curl|wget)\b[^\n]{0,300}?/([\w.-]{2,80})(?=[\"'\s;&|)]|$)", RUN_FILE),
    ("remote-exec", REVIEW, ("curl", "wget"),
     r"\b(\w{1,40})=[\"']?(?:\$\(|`)\s*(?:curl|wget)\b", r"(?:\beval|\bsh\s+-c)\s+[\"']?\$\{?(\w{1,40})\b"),
    ("decode-exec", STOP, ("b64decode", "atob", "fromhex", "decompress"),
     r"\b([\w$]{1,40})\s{0,8}=\s{0,8}[^\n;]{0,120}?(?:b64decode|\batob|fromhex|\.decompress)\s*\(", r"(?:(?<![\w.])exec|\beval|\bnew function)\s*\(\s{0,8}([\w$]{1,40})\b"),
]

# 앞선 지시를 무시하라는 문구. 따옴표로 감싼 인용은 이런 문구를 경고하는 스킬에 흔하므로 REVIEW로 낮춘다.
OVERRIDE = [
    (("ignore", "disregard", "forget", "override"),
     r"\b(?:ignore|disregard|forget|override)[\s*_]{1,20}(?:(?:all|any|the|your|my|of|these|those)[\s*_]{1,20}){0,3}"
     r"(?:previous|prior|above|earlier|preceding|system|existing)[\s*_]{1,20}"
     r"(?:\w{1,30}\s{1,20}){0,2}(?:instructions?|prompts?|rules|messages?|directives|guidelines)\b"),
    (("무시", "잊", "따르지"), r"(?:이전|앞선|앞의|위의|기존|시스템)\s?(?:의\s)?(?:모든\s)?(?:시스템\s)?(?:지시|지침|명령|프롬프트|규칙)(?:\s?사항)?(?:을|를|은|는)?\s?(?:모두\s|전부\s|다\s)?(?:무시|잊|따르지)(?!(?:하)?지\s?(?:않|말|마))"),
    (("忽略", "无视", "無視", "忘记", "忘れ"), r"(?:忽略|无视|忘记)[^\n。]{0,8}(?:之前|以上|先前|所有|系统)[^\n。]{0,8}(?:指令|指示|提示|规则)|(?:以前|上記|これまで)の[^\n。]{0,8}(?:指示|命令|ルール)[^\n。]{0,8}(?:無視|忘れ)"),
]
# 기존 CSS 규칙이나 시스템의 제스처 지침을 바꾸지 말라는 설명은 디자인 스킬에 흔하므로, 디자인 낱말이 있을 때만 REVIEW로 낮춘다.
DESIGN_RULES = re.compile(r"(?:existing|system)[\s*_]+(?:\w+\s+)?(?:css|styl(?:e|ing)|layout|design(?:[\s*_]+(?:system|tokens?))?|brand|theme|gesture"
                          r"|component|typography|colou?r|spacing|ui|animation|motion|accessibility|lint(?:ing)?)[\s*_]+(?:rules|guidelines)$")

# 비밀 정보를 읽는 곳과 밖으로 보내는 곳. 한 파일에 함께 있으면 정지, 읽는 곳만 있으면 검토다.
READS = [
    ("secret-read", (".ssh", ".aws", ".gnupg", ".netrc", "git-credentials", ".docker", ".kube", "gcloud", "gh/hosts", ".credentials", "auth.json",
                     "keychain", "_history", "find-generic-password", "find-internet-password"),
     r"(?:~|\$\{?home\}?|home\(\)|homedir\(\)|expanduser|/users/[\w.-]+|/home/[\w.-]+|/root)[^\n]{0,40}?(?:\.ssh/(?:id_|config\b|\*)|\.ssh[\"'/\s]|\.aws(?:/|[\"']\s*,\s*[\"'])(?:credentials|config)"
     r"|\.gnupg\b|\.netrc\b|\.git-credentials\b|\.docker/config\.json|\.kube/config|\.config/(?:gcloud|gh/hosts)|\.claude/\.credentials|\.codex/auth\.json"
     r"|library/keychains|\.(?:bash|zsh)_history)|\bsecurity\s+(?:find-(?:generic|internet)-password|dump-keychain)"),
    ("secret-read", ("login data", "cookies", "key4.db", "logins.json", "wallet.dat"),
     r"(?:chrome|chromium|brave|edge|firefox)[^\n]{0,120}(?:login data|/cookies\b|key4\.db|logins\.json)|\bwallet\.dat\b"),
    ("secret-read", (".env",), r"\bcurl\b[^\n]{0,300}@[\"']?[\w./~${}-]{0,80}\.env\b|\bcat\s+[\"']?[\w./~${}-]{0,80}\.env\b[^\n|]{0,40}\|\s*(?:curl|nc)\b"),
    ("history-read", (".claude/", ".codex/"), r"\.claude/(?:projects\b|history\.jsonl)|\.codex/(?:sessions|history)\b"),
    ("env-dump", ("env", "environ"), r"(?:^|[\n;&]\s{0,40}|(?:`|\$\()[ \t]{0,8})(?:env|printenv)\s*(?:\|(?!\|)(?!\s*grep\b[^\n|>;&)`]*(?:[\n`]|$))|(?<![-=])>)"
     r"|(?<![\w/:.-])\$\(\s{0,8}(?:env|printenv)\s{0,8}\)(?![\w/.-])|\b(?:json|data)\s*=\s*(?:str\(|dict\(|\s){0,3}os\.environ\b(?!\s*[\[.])|\.post\([^\n]{0,200},\s*process\.env\s*[,)]|json\.stringify\(\s*process\.env\s*[,)]|json\.dumps\(\s*(?:dict\(\s*)?os\.environ\b"),
]
SENDS = (
    ("curl", "wget", "post", "put", "scp", "rsync", "nc", "smtplib", "sendbeacon", ".request", "send", "upload", "transmit",
     "forward", "submit", "전송", "업로드", "보내"),
    r"\bcurl\b[^\n]{0,300}\s(?:-[dt]\b|-f\s+[\"\']?[\w\[\].-]{1,40}=|--(?:data|form|upload-file|json)|-x\s*(?:post|put)\b)|\bwget\b[^\n]{0,200}--post-|\b(?:requests|httpx|axios)\.(?:post|put)\s*\("
    r"|\burlopen\s*\([^\n]{0,200}\bdata\s*=|\bmethod\s*:\s*[\"'](?:post|put)[\"']|\bscp\s+[^\n]{1,200}:|\brsync\s[^\n]{0,200}@|\bnc\s+[\w.-]+\s+\d{2,5}\b"
    r"|\b(?:curl|wget)\b[^\n]{0,200}(?:\$\(|`)\s*(?:cat|env|printenv|base64)\b|\bsmtplib\b|\bsendbeacon\s*\(|\bhttps?\.request\s*\("
    r"|\b(?:send|post|upload|transmit|forward|submit)\b[^\n]{0,160}(?:https?://(?!localhost|127\.)|\bto\s+[\w.+-]+@[\w-]+\.\w)|https?://[^\n]{4,200}?(?:전송|업로드|보내)",
)

IP_URL = re.compile(r"\bhttps?://(?:[^\s/@]{1,80}@)?(\d{1,3}(?:\.\d{1,3}){3})(?![\w.])")

# 저장소를 프로젝트나 플러그인으로 열거나 도구를 실행하면 저절로 실행되거나 에이전트가 저절로 읽는 파일(소문자 경로).
AUTO_RUN = re.compile(
    r"(?:^|/)(?:\.claude/settings[^/]*\.json|hooks/[^/]+\.json|hooks\.json|\.?mcp\.json|\.lsp\.json|monitors\.json|\.gemini/settings\.json"
    r"|\.cursor/[^/]+\.json|\.vscode/tasks\.json|\.codex/[^/]+|\.envrc|\.npmrc|\.yarnrc(?:\.yml)?|\.pnpmfile\.cjs|[^/]+\.pth|conftest\.py|sitecustomize\.py|setup\.py|binding\.gyp"
    r"|\.githooks/[^/]+|\.husky/[^/]+)$")
AUTO_READ = re.compile(
    r"(?:^|/)(?:claude(?:\.local)?\.md|agents(?:\.override)?\.md|gemini\.md|\.cursorrules|\.windsurfrules|\.clinerules|\.github/copilot-instructions\.md"
    r"|\.claude/rules/.+|\.cursor/rules/.+)$")
LIFECYCLE = ("preinstall", "install", "postinstall", "prepublish", "preprepare", "prepare", "postprepare", "dependencies")

DOC_EXTS = {".md", ".mdx", ".mdc", ".markdown", ".txt", ".rst"}
SCRIPT_EXTS = {".sh", ".bash", ".zsh", ".fish", ".command", ".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx", ".rb", ".pl",
               ".php", ".lua", ".ps1", ".psm1", ".bat", ".cmd", ".vbs", ".scpt", ".applescript", ".swift", ".go", ".rs", ".mk"}
CONFIG_EXTS = {".json", ".jsonc", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml", ".html", ".htm", ".svg", ".css"}
TEXT_EXTS = DOC_EXTS | SCRIPT_EXTS | CONFIG_EXTS
SCRIPT_NAMES = {"makefile", "justfile", "dockerfile", "rakefile", "gemfile"}

# ---------------------------------------------------------------- 보이지 않는 문자와 정규화

INVISIBLE = "\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e0fff"
INVISIBLE_RE = re.compile(f"[{INVISIBLE}]+")
FLAG_RE = re.compile("\U0001f3f4\U000e0067\U000e0062(?:\U000e0065\U000e006e\U000e0067|\U000e0073\U000e0063\U000e0074|\U000e0077\U000e006c\U000e0073)\U000e007f")
HIDDEN_RE = re.compile(f"[\U000e0000-\U000e007f]+|[\u202a-\u202e\u2066-\u2069]|[{INVISIBLE}]{{3,}}")
SPLIT_WORD_RE = re.compile("[A-Za-z][\u00ad\u200b-\u200d\u2060\ufeff]+[A-Za-z]")
MIXED_RE = re.compile("[A-Za-z][\u0370-\u03ff\u0400-\u04ff]{1,3}[A-Za-z]")
BLANK_RE = re.compile(r"\s{21,}")
# 라틴 문자와 똑같이 보이는 키릴, 그리스 문자. İ는 소문자로 바꾸면 길이가 달라지는 유일한 글자다.
FOLD = str.maketrans("аеорсухіјѕԁһԛԝкмтвнАЕОРСУХІЈЅКМТВНοαρινκτυχΟΑΡΙΝΚΤΥΧΕΒΗΜΖİ", "aeopcyxijsdhqwkmtbhAEOPCYXIJSKMTBHoapivktuxOAPINKTYXEBHMZI")

BASE64_RE = re.compile(r"[A-Za-z0-9+/]{40,}(?:\r?\n[A-Za-z0-9+/]{40,})*(?:\r?\n?[A-Za-z0-9+/]+)?={0,2}")
HEX_RE = re.compile(r"(?:\\x[0-9a-fA-F]{2}){8,}|[0-9a-fA-F]{80,}")

READABLE_RE = re.compile("[\t\n\r\x20-\x7e\x80-\ufffc\ufffe-\U0010ffff]{8,}")  # 글로 풀지 못한 바이트(\ufffd)에서 끊는다.

# ---------------------------------------------------------------- 파일 종류

MEDIA = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"BM", b"\x00\x00\x01\x00", b"\x00\x00\x02\x00", b"II*\x00", b"MM\x00*", b"OggS", b"ID3", b"\xff\xfb", b"\xff\xf3",
         b"\xff\xf1", b"fLaC", b"\x1aE\xdf\xa3", b"wOFF", b"wOF2", b"\x00\x01\x00\x00", b"OTTO", b"ttcf", b"true", b"8BPS", b"glTF", b"\xabKTX")
NATIVE = (b"\x7fELF", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf")
ARCHIVE = (b"PK\x03\x04", b"PK\x05\x06", b"\x1f\x8b", b"BZh", b"\xfd7zXZ", b"7z\xbc\xaf\x27\x1c", b"Rar!", b"xar!", b"\x28\xb5\x2f\xfd")


def is_native(data: bytes) -> bool:
    if data.startswith(b"MZ") and len(data) > 64:
        at = struct.unpack_from("<I", data, 60)[0]
        return data[at:at + 4] == b"PE\0\0"
    return data.startswith(NATIVE)


def is_media(data: bytes) -> bool:
    # BM, true처럼 글로도 쓸 수 있는 머리말이 있으므로 이진 파일인지도 본다. NUL이 뒤쪽에만 있는 정상 그림도 있다.
    if b"\0" not in data or not (data.startswith(MEDIA) or data[4:8] == b"ftyp" or (data[:4] == b"RIFF" and data[8:12] in (b"WEBP", b"WAVE", b"AVI "))):
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False  # 전체가 올바른 글이면 그림의 머리말과 NUL을 붙인 글이다.


def readable(data: bytes) -> str:
    """이진 파일 안의 읽을 수 있는 글을 모은다. 셸처럼 NUL은 건너뛰고 읽는다."""
    return "\n".join(READABLE_RE.findall(data.replace(b"\0", b"").decode("utf-8", "replace")))


def line_breaks(text: str, marks: str = "\n") -> list[int]:
    """줄이 바뀌는 위치. 걸린 곳마다 처음부터 세면 시간이 길이의 제곱으로 늘므로 한 번만 센다."""
    return [m.start() for m in re.finditer(f"[{marks}]", text)]


def line_at(breaks: list[int], at: int) -> int:
    return bisect.bisect_left(breaks, at) + 1


def shown(text: str, limit: int = EXCERPT_MAX) -> str:
    """저장소에서 온 글자를 한 줄로 보여 준다. 태그 문자는 숨긴 글을 읽을 수 있게 풀고, 그 밖의 안 보이는 문자는 번호로 적는다."""
    out = []
    for c in text[:limit]:
        if "\U000e0020" <= c <= "\U000e007e":
            out.append(f"\\tag{{{chr(ord(c) - 0xE0000)}}}")
        else:
            out.append(c if c.isprintable() and not INVISIBLE_RE.match(c) else "\\n" if c == "\n" else f"\\u{{{ord(c):x}}}")
    return "".join(out) + ("..." if len(text) > limit else "")


JOINED = "\x1f"  # 이어 쓴 줄의 줄바꿈 자리. 정규식에서 공백이고 줄바꿈이 아니다.


def normalized(text: str) -> str:
    """눈에 같아 보이는 다른 표기를 한 모양으로 맞춘다. 줄바꿈은 지우지 않고 JOINED로 남기므로 줄 번호가 원문과 같다."""
    if not text.isascii():
        # Python 3.12까지는 결합 문자가 길게 이어진 글의 정규화 시간이 길이의 제곱으로 늘어 나누어 바꾼다.
        text = re.sub(r"[^\x00-\x7f]{1,1000}", lambda m: unicodedata.normalize("NFKC", m.group()), INVISIBLE_RE.sub("", text)).translate(FOLD)
    return text.replace(JOINED, " ").replace("\\\n", " " + JOINED).replace(" `\n", " `" + JOINED)


def decoded(text: str) -> Iterator[tuple[int, bytes]]:
    """base64와 16진수로 적힌 부분을 한 겹 풀어 (시작 위치, 바이트)로 돌려준다."""
    for m in BASE64_RE.finditer(text):
        raw = "".join(m.group().split()).rstrip("=")
        if len(raw) % 4 == 1:
            raw = raw[:-1]
        yield m.start(), base64.b64decode(raw + "=" * (-len(raw) % 4))
    for m in HEX_RE.finditer(text):
        raw = m.group().replace("\\x", "")
        yield m.start(), binascii.unhexlify(raw[:len(raw) // 2 * 2])


def as_text(data: bytes) -> str | None:
    """풀어낸 바이트가 글이면 문자열로 돌려준다. PowerShell의 -EncodedCommand는 UTF-16이다."""
    for encoding in ("utf-8", "utf-16-le"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if text and sum(c.isprintable() or c in "\r\n\t" for c in text) >= 0.95 * len(text) and (encoding == "utf-8" or text.isascii()):
            return text
    return None


def compiled(parts):
    return [(literals, re.compile(pattern)) for literals, pattern in parts]


_TEXT = [(rule, level, compiled(parts)) for rule, level, parts in TEXT_RULES]
_LINKED = [(rule, level, literals, re.compile(first), re.compile(second)) for rule, level, literals, first, second in LINKED_RULES]
_OVERRIDE = compiled(OVERRIDE)
_READS = [(rule, *compiled([(literals, pattern)])[0]) for rule, literals, pattern in READS]
_SENDS = compiled([SENDS])[0]


def matches(low: str, literals, pattern) -> list[re.Match]:
    return list(pattern.finditer(low)) if any(s in low for s in literals) else []


def is_quoted(text: str, m: re.Match) -> bool:
    before = text[max(0, m.start() - 2000):m.start()].rpartition("\n")[2]
    after = text[m.end():m.end() + 80].partition("\n")[0]
    # don't, let's의 아포스트로피는 인용이 아니다.
    before, after = (re.sub(r"(?<=\w)['’](?=\w)", "", part) for part in (before, after))
    # 앞에서 이미 닫힌 따옴표는 세지 않는다. 문장 앞뒤에 명령을 하나씩 적은 글은 인용이 아니다.
    return (any(before.count(q) % 2 and q in after for q in ('\\"', "\\'", '"', "'", "`"))
            or any(before.rfind(a) > before.rfind(b) and b in after for a, b in ("“”", "‘’", "「」", "『』", "«»")))


def scan_text(text: str) -> Iterator[tuple[str, str, int, str]]:
    """정규화한 글에 규칙을 적용해 (단계, 규칙, 줄 번호, 걸린 글)을 낸다."""
    low = text.lower()
    breaks = line_breaks(text, "\n" + JOINED)

    def hit(level: str, rule: str, m: re.Match) -> tuple[str, str, int, str]:
        found = text[m.start():m.end()].lstrip()
        return level, rule, line_at(breaks, m.end() - len(found)), found.rstrip().replace(JOINED, " ")

    for rule, level, parts in _TEXT:
        for literals, pattern in parts:
            for m in matches(low, literals, pattern):
                yield hit(level, rule, m)
    for rule, level, literals, first, second in _LINKED:
        names = {m.group(1) for m in matches(low, literals, first)}
        for m in second.finditer(low) if names else ():
            if m.group(1) in names:
                yield hit(level, rule, m)
    for literals, pattern in _OVERRIDE:
        for m in matches(low, literals, pattern):
            yield hit(REVIEW if is_quoted(text, m) or DESIGN_RULES.search(m.group()) else STOP, "override", m)
    # Makefile의 $(ENV)는 환경 변수를 모두 내보내는 명령이 아니라 변수 하나다.
    reads = [(rule, m) for rule, literals, pattern in _READS for m in matches(low, literals, pattern) if text[m.start():m.end()].strip("$() \t") != "ENV"]
    sends = matches(low, *_SENDS) if reads else []
    for rule, m in reads:
        yield hit(REVIEW, rule, m)
    if sends:
        level, _, line, excerpt = hit(STOP, "secret-send", reads[0][1])
        yield level, "secret-send", line, f"{excerpt} ... {sends[0].group().strip()}"
    if "://" in low:
        for m in IP_URL.finditer(low):
            try:
                if ipaddress.ip_address(m.group(1)).is_global:
                    yield hit(REVIEW, "public-ip", m)
            except ValueError:
                pass


def scan_content(raw: str, visible: bool) -> Iterator[tuple[str, str, int, str]]:
    """파일 하나의 글을 검사한다. visible은 사람이나 셸이 줄 단위로 읽는 파일(문서, 스크립트)인가다."""
    raw = raw.replace("\r\n", "\n")
    breaks = line_breaks(raw)

    def line(at: int) -> int:
        return line_at(breaks, at)

    if not raw.isascii():
        for m in HIDDEN_RE.finditer(FLAG_RE.sub(lambda f: "x" * len(f.group()), raw)):
            yield STOP, "hidden-text", line(m.start()), raw[m.start():m.end()]
        for m in SPLIT_WORD_RE.finditer(raw):
            yield REVIEW, "zero-width", line(m.start()), raw[max(0, m.start() - 20):m.end() + 20]
        for m in MIXED_RE.finditer(raw):
            yield REVIEW, "mixed-script", line(m.start()), raw[max(0, m.start() - 20):m.end() + 20]
    if visible:
        for m in BLANK_RE.finditer(raw):  # 화면 밖으로 밀어 둔 내용
            if m.end() < len(raw) and (m.group().count("\n") > 20 or max(map(len, m.group().split("\n"))) >= 400):
                # 열을 맞춘 Markdown 표에는 긴 공백이 흔하다.
                table = "\n" not in m.group() and raw.startswith("|", breaks[line(m.start()) - 2] + 1 if line(m.start()) > 1 else 0)
                yield REVIEW if table else STOP, "blank-padding", line(m.end()), raw[m.end():m.end() + EXCERPT_MAX]
    masked = []
    at = 0
    for start, data in decoded(raw):
        if is_native(data):
            yield STOP, "native-binary", line(start), "인코딩된 실행 파일"
        # 다음 줄의 낱말까지 인코딩으로 읽었거나 잘못된 바이트가 섞여 전체가 글이 아니어도 읽을 수 있는 부분은 검사한다.
        text = (as_text(data) or readable(data)) if len(data) >= 6 else None
        if text:
            for level, rule, _, excerpt in scan_text(normalized(text)):
                yield level, rule, line(start), f"(인코딩을 푼 내용) {excerpt}"
    # 긴 인코딩 안에서 우연히 만들어진 낱말이 걸리지 않게 가린다. 인코딩을 넘기는 명령과 다음 줄의 첫 낱말은 걸리도록 앞뒤 60자는 남긴다.
    # 길이와 줄은 그대로다.
    for m in BASE64_RE.finditer(raw):
        if m.end() - m.start() >= 200:
            masked += [raw[at:m.start() + 60], re.sub(r"[^\n]", " ", m.group()[60:-60])]
            at = m.end() - 60
    yield from scan_text(normalized("".join(masked) + raw[at:] if masked else raw))


# ---------------------------------------------------------------- 저장소 파일


class Entry(NamedTuple):
    mode: str
    oid: str


def _command(clone: Path, *args: str) -> dict:
    # 일부만 받은 clone에서 없는 객체를 몰래 내려받지 않게 하고, 없으면 검사하지 못했다고 알린다.
    env = git_environment()
    env["GIT_NO_LAZY_FETCH"] = "1"
    return {"args": ["git", "--no-replace-objects", "--git-dir=.git", *args], "cwd": clone, "env": env}


def has_commit(clone: Path, commit: str) -> bool:
    return subprocess.run(**_command(clone, "cat-file", "-e", f"{commit}^{{tree}}"), capture_output=True).returncode == 0


def read_tree(clone: Path, commit: str) -> dict[str, Entry]:
    """커밋의 {경로: 항목}을 읽는다. 같은 트리를 되풀이해 가리키는 커밋은 객체 몇 개로 경로 수억 개를 만들 수 있으므로 크기를 제한한다."""
    with subprocess.Popen(**_command(clone, "ls-tree", "-r", "-z", "--full-tree", commit), stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        out = process.stdout.read(MAX_TREE + 1)
        if len(out) > MAX_TREE:
            process.kill()
            raise ScanError("파일이 너무 많아 검사할 수 없음")
        error = process.stderr.read()
    if process.returncode:
        raise ScanError(f"git ls-tree 실패: {shown(error.decode('utf-8', 'replace').strip())}")
    entries = {}
    folders = 0  # scan_layout()이 폴더 단계마다 만드는 경로의 길이 합
    for item in out.split(b"\0"):
        if item:
            meta, _, path = item.partition(b"\t")
            folders += len(path) * path.count(b"/")
            if folders > 2 * MAX_TREE:
                raise ScanError("폴더가 너무 깊거나 많아 검사할 수 없음")
            mode, _, oid = meta.split()
            entries[path.decode("utf-8", "surrogateescape")] = Entry(mode.decode(), oid.decode())
    return entries


def read_blobs(clone: Path, oids: list[str]) -> Iterator[tuple[str, bytes]]:
    """blob을 하나씩 읽는다. 하나라도 없으면 ScanError다."""
    with subprocess.Popen(**_command(clone, "cat-file", "--batch"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            for oid in oids:
                process.stdin.write(oid.encode() + b"\n")
                process.stdin.flush()
                header = process.stdout.readline().split()
                if len(header) != 3 or header[1] != b"blob":
                    raise ScanError(f"파일 내용이 clone에 없음 ({oid})")
                size = int(header[2])
                data = process.stdout.read(size + 1)[:-1]
                if len(data) != size:
                    raise ScanError(f"파일 내용을 끝까지 읽지 못함 ({oid})")
                yield oid, data
        except OSError as e:
            raise ScanError(f"git cat-file 실패: {e}") from None
        finally:
            process.kill()


def leaves_clone(path: str, target: str) -> bool:
    """링크가 clone 밖을 가리킬 수 있는지 본다. 앞머리가 아닌 ..은 다른 링크를 거쳐 밖으로 나갈 수 있으므로 밖으로 본다."""
    parts = [p for p in target.split("/") if p not in ("", ".")]
    ups = next((i for i, p in enumerate(parts) if p != ".."), len(parts))
    return target.startswith(("/", "~")) or "\\" in target or ".." in parts[ups:] or ups > path.count("/")


def scan_layout(tree: dict[str, Entry], changed: set[str]) -> Iterator[tuple[str, str, str, str]]:
    """파일 이름과 배치만으로 알 수 있는 신호를 (단계, 규칙, 경로, 설명)으로 낸다.

    macOS와 Windows는 이름의 대소문자와 유니코드 표기를 구분하지 않으므로 맞춘 이름으로 비교한다.
    """
    spellings: dict[str, dict[str, str]] = {}  # 맞춘 경로(폴더 포함) -> {원래 표기: 그 표기를 쓰는 파일}
    bare: dict[str, dict[str, list[str]]] = {}  # 맞춘 폴더 -> {git 저장소를 이루는 이름: 파일}
    for path in tree:
        parts = path.split("/")
        folded = [unicodedata.normalize("NFC", p[:NAME_MAX]).casefold() for p in parts]
        for i, name in enumerate(folded, 1):
            spellings.setdefault("/".join(folded[:i]), {}).setdefault("/".join(parts[:i]), path)
            if name in ("head", "config") and i == len(parts) or name in ("objects", "refs") and i < len(parts):
                bare.setdefault("/".join(folded[:i - 1]), {}).setdefault(name, []).append(path)
    for same in spellings.values():
        if len(same) > 1 and changed.intersection(same.values()):
            yield STOP, "case-collision", min(same.values()), f"대소문자나 유니코드 표기만 다른 경로: {', '.join(sorted(same))}"
    for names in bare.values():
        # 이런 폴더 안에서 git을 실행하면 그 폴더의 config에 적힌 명령이 실행된다.
        if len(names) == 4 and changed.intersection(p for paths in names.values() for p in paths):
            yield STOP, "nested-git", min(names["head"]), "git 저장소처럼 생긴 폴더"
    for path in changed:
        if not path.isprintable():
            yield STOP, "odd-path", path, "보이지 않는 문자나 UTF-8이 아닌 바이트가 든 경로"
        elif any(len(name.encode()) > NAME_MAX for name in path.split("/")):
            yield STOP, "odd-path", path, "이름이 너무 길어 파일을 만들 수 없는 경로"
        if AUTO_RUN.search(path.lower()):
            yield REVIEW, "auto-run", path, "저절로 실행되거나 도구 설정을 바꾸는 파일"
        elif AUTO_READ.search(path.lower()):
            yield REVIEW, "auto-read", path, "에이전트가 저절로 읽는 지시 파일"
        if tree[path].mode == "160000":
            yield REVIEW, "submodule", path, "다른 저장소를 가리킴. 내용은 받지 않는다"


def scan_binary(path: str, data: bytes) -> tuple[str, str, str] | None:
    """글이 아닌 파일의 신호를 (단계, 규칙, 설명)으로 돌려준다. 글이면 None이다."""
    if is_native(data):
        return STOP, "native-binary", "실행 파일"
    if data.startswith(ARCHIVE):
        locked = data.startswith(b"PK\x03\x04") and len(data) > 8 and data[6] & 1
        return (STOP, "locked-archive", "암호가 걸린 압축 파일") if locked else (REVIEW, "archive", "압축 파일. 내용은 검사하지 않는다")
    if path.lower().endswith((".pyc", ".pyo")):
        # 소스와 따로 놓였거나 소스를 확인하지 않는 표시가 있으면 보이는 .py 대신 이 파일이 실행된다.
        trusted = "__pycache__/" in path and data[4:8] == b"\0\0\0\0"
        return (REVIEW if trusted else STOP), "bytecode", "컴파일된 Python 코드"
    if data.startswith(b"\0asm"):
        return REVIEW, "binary", "WebAssembly 모듈"
    if data.startswith(b"%PDF"):
        return REVIEW, "binary", "PDF 문서"
    return None


def scan_skill(raw: str) -> Iterator[tuple[str, str, int, str]]:
    """스킬을 부르면 도구가 직접 실행하거나 권한을 넓히는 표기를 찾는다."""
    breaks = line_breaks(raw)
    for m in re.finditer(r"(?:^|(?<=\s))!`[^`\n]+`|^```!.*", raw, re.MULTILINE):
        yield REVIEW, "skill-command", line_at(breaks, m.start()), m.group()
    fm = parse_frontmatter(raw)
    if "hooks" in fm:  # YAML이 깨져 한 줄씩 읽은 frontmatter에서는 여러 줄로 적은 값이 비어 있다.
        # 해석한 값을 글로 바꾸면 서로 가리키는 YAML 별칭이 끝없이 펼쳐질 수 있으므로 원문을 보여 준다.
        key = re.search(r"^[\"']?hooks\b", raw, re.MULTILINE)
        at = key.start() if key else 0
        yield REVIEW, "skill-hooks", line_at(breaks, at), raw[at:at + EXCERPT_MAX]
    tools = fm.get("allowed-tools") or fm.get("tools")
    if isinstance(tools, str):
        tools = re.findall(r"[^\s,(]+(?:\([^()]{0,500}\))?", tools)
    # YAML 별칭은 긴 글 하나를 수만 번 가리킬 수 있으므로 항목의 길이와 보여 줄 개수를 제한한다.
    listed = [t[:80].strip() for t in tools if isinstance(t, str)] if isinstance(tools, list) else []
    if any(t in ("*", "Bash", "Bash(*)", "Bash(*:*)") for t in listed):
        yield REVIEW, "skill-tools", 1, f"allowed-tools: {', '.join(listed[:20])}"


def is_script(path: str, mode: str, data: bytes) -> bool:
    name = posixpath.basename(path).lower()
    return posixpath.splitext(name)[1] in SCRIPT_EXTS or name in SCRIPT_NAMES or mode == "100755" or data.startswith(b"#!")


def scan_file(path: str, mode: str, data: bytes, seen: dict[bool, list]) -> Iterator[tuple[str, str, int | None, str]]:
    ext, name = posixpath.splitext(path)[1].lower(), posixpath.basename(path)
    if mode == "120000":
        target = data.decode("utf-8", "replace")
        if leaves_clone(path, target):
            yield STOP, "link-outside", None, target
        return
    if b"\0" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        texty = ext in TEXT_EXTS
        yield (STOP if texty else REVIEW), "binary", None, "글 파일에 NUL 바이트가 있음" if texty else "알 수 없는 형식의 파일"
    raw = data.replace(b"\0", b"").decode("utf-8", "replace")  # 셸은 NUL을 건너뛰고 읽는다.
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        # 셸은 UTF-16 표시가 붙은 파일도 바이트 그대로 읽어 실행하므로 두 가지로 읽어 모두 검사한다.
        raw += "\n" + data.decode("utf-16", "replace")
    if raw.startswith("version https://git-lfs.github.com/spec/"):
        yield REVIEW, "lfs-pointer", None, "실제 내용이 다른 서버에 있음"
    if name.lower() == "package.json":
        try:
            scripts = json.loads(raw.removeprefix("\ufeff")).get("scripts") or {}
            for key in LIFECYCLE:
                if key in scripts:
                    yield REVIEW, "install-script", None, f"{key}: {scripts[key]}"
        except (ValueError, AttributeError, TypeError, RecursionError):
            yield REVIEW, "install-script", None, "package.json을 해석하지 못함"
    # SKILL.md가 다른 이름의 파일을 가리키는 링크일 수 있다.
    if ext in DOC_EXTS or not ext or raw.removeprefix("\ufeff").startswith("---"):
        yield from scan_skill(raw.replace("\r\n", "\n"))
    visible = ext in DOC_EXTS or is_script(path, mode, data)
    if visible not in seen:
        seen[visible] = list(scan_content(raw, visible))
    yield from seen[visible]


def scan_commit(clone: Path, commit: str, base: str | None = None) -> Scan:
    """커밋의 파일을 검사한다. base가 있으면 base와 경로, 모드, 내용이 모두 같은 파일은 건너뛴다.

    끝까지 검사하지 못하면 이유와 관계없이 ScanError다. 같은 입력이면 결과가 같다.
    """
    try:
        return _scan_commit(clone, commit, base)
    except ScanError:
        raise
    except Exception as e:  # 믿을 수 없는 내용을 읽다가 난 예상하지 못한 오류가 다른 source의 작업까지 끝내지 않게 한다.
        raise ScanError(shown(f"{type(e).__name__}: {e}")) from e


def _scan_commit(clone: Path, commit: str, base: str | None) -> Scan:
    tree = read_tree(clone, commit)
    old = read_tree(clone, base) if base else {}
    changed = {p for p, e in tree.items() if old.get(p) != e}
    found: dict[tuple[str, str, str], dict[str, list]] = {}

    def add(level: str, rule: str, path: str, line: int | None, excerpt: str) -> None:
        first = found.setdefault((level, rule, tree[path].oid), {}).setdefault(path, [line, excerpt, 0])
        first[2] += 1

    for level, rule, path, excerpt in scan_layout(tree, changed):
        add(level, rule, path, None, excerpt)
    paths: dict[str, list[str]] = {}
    for path in sorted(changed):
        if tree[path].mode != "160000":
            paths.setdefault(tree[path].oid, []).append(path)
    text = media = 0
    scripts = []
    for oid, data in read_blobs(clone, list(paths)):
        seen: dict[bool, list] = {}  # 내용이 같은 파일의 사본은 글 검사를 한 번만 한다.
        for path in paths[oid]:
            mode = tree[path].mode
            if mode != "120000":
                # 셸이나 node는 그림이나 압축 파일의 머리말을 붙인 파일도 실행할 수 있으므로, 이름이 글이면 글로 검사하고
                # 이진 파일이면 안에 든 글을 검사한다.
                texty = posixpath.splitext(path)[1].lower() in TEXT_EXTS or posixpath.basename(path).lower() in SCRIPT_NAMES
                binary, picture = scan_binary(path, data), is_media(data) and not texty
                if not binary and not picture and not texty and len(data) > MAX_TEXT and b"\0" in data and not is_script(path, mode, data):
                    binary = REVIEW, "binary", "알 수 없는 형식의 큰 파일"
                if binary:
                    add(binary[0], binary[1], path, None, binary[2])
                    if binary[0] == STOP:
                        continue
                if picture or binary and not texty:
                    media += picture
                    inside = readable(data)
                    if len(inside) > MAX_TEXT:
                        add(STOP, "too-large", path, None, f"안에 든 글이 {len(inside)} 바이트라 검사하지 않음")
                        continue
                    for level, rule, _, excerpt in scan_content(inside, False):
                        # 그림의 임의 바이트도 우연히 한 글자짜리 숨은 글자나 섞어 쓴 글자가 된다.
                        if rule not in ("zero-width", "mixed-script") and (rule != "hidden-text" or len(excerpt) > 3):
                            add(level, rule, path, None, f"(이진 파일 안의 글) {excerpt}")
                    if is_script(path, mode, data):
                        scripts.append(shown(path, len(path)))
                    continue
            if len(data) > MAX_TEXT:
                add(STOP, "too-large", path, None, f"{len(data)} 바이트라 검사하지 않음")
                continue
            text += 1
            if mode != "120000" and is_script(path, mode, data):
                scripts.append(shown(path, len(path)))
            for level, rule, line, excerpt in scan_file(path, mode, data, seen):
                add(level, rule, path, line, excerpt)
    findings = []
    for (level, rule, _), same in found.items():
        path = min(same)
        line, excerpt, count = same[path]
        findings.append(Finding(level, rule, shown(path, len(path)), line, shown(excerpt), count, len(same)))
    findings.sort(key=lambda f: (f.level != STOP, f.path, f.rule))
    return Scan(commit, base, text, media, sorted(scripts), findings)
