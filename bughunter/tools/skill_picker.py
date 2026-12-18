#!/usr/bin/env python3
"""skill_picker.py — deterministic inbuilt-skill selection for bb-stack tasks.

The CSO/Prompt Engineer must not pick skills by vibes: junction between a
task (lead class + endpoint + technologies + phase) and the repo's 100+
inbuilt skills (`skills/<name>/SKILL.md`, the `hunt-*` family and supporters)
is made here, by rules, identically every run.

    python3 skill_picker.py pick --class idor --endpoint /api/v2/invoices/{id} --tech graphql
    python3 skill_picker.py pick --skill hunt-sqli --endpoint /search --phase validate
    python3 skill_picker.py pick --endpoint https://api.example.com/graphql --phase recon --json

Output (text): one skill per line, primary first —
    hunt-idor  skills/hunt-idor/SKILL.md  primary: class 'idor' (lead skill)
    graphql-audit  skills/graphql-audit/SKILL.md  matched 'graphql' in endpoint/tech

JSON adds the `command` shortcut where an es-* command wraps the skill
(/es-scope, /es-hunt, …), emitted only if that command file actually exists.

This complements — does not replace — `hunt-dispatch` (the /hunt mode
skill-set loader) and lead_board's signal routing (which chooses the lead's
primary hunt-* skill; pass it via --skill to pin it).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

_TOOLS = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_TOOLS))
SKILLS_ROOT = os.path.join(_REPO, "skills")
COMMANDS_ROOT = os.path.join(_REPO, "commands")

# canonical class -> primary hunt-* skill (lead skill wins when passed)
PRIMARY = {
    "idor": "hunt-idor", "bola": "hunt-idor",
    "auth-bypass": "hunt-auth-bypass", "authentication-bypass": "hunt-auth-bypass",
    "ato": "hunt-ato", "account-takeover": "hunt-ato",
    "ssrf": "hunt-ssrf", "sqli": "hunt-sqli", "sql-injection": "hunt-sqli",
    "nosqli": "hunt-nosqli", "xss": "hunt-xss", "dom-xss": "hunt-dom",
    "graphql": "hunt-graphql", "grpc": "hunt-grpc", "websocket": "hunt-websocket",
    "cors": "hunt-cors", "csrf": "hunt-csrf", "open-redirect": "hunt-open-redirect",
    "file-upload": "hunt-file-upload", "lfi": "hunt-lfi",
    "path-traversal": "hunt-lfi", "ssti": "hunt-ssti", "xxe": "hunt-xxe",
    "rce": "hunt-rce", "command-injection": "hunt-rce",
    "deserialization": "hunt-deserialization", "jwt": "hunt-jwt-crypto",
    "oauth": "hunt-oauth", "oidc": "hunt-oauth", "saml": "hunt-saml",
    "mfa": "hunt-mfa-bypass", "mfa-bypass": "hunt-mfa-bypass",
    "session": "hunt-session", "host-header": "hunt-host-header",
    "cache-poison": "hunt-cache-poison", "http-smuggling": "hunt-http-smuggling",
    "clickjacking": "hunt-clickjacking", "business-logic": "hunt-business-logic",
    "race": "hunt-race-condition", "race-condition": "hunt-race-condition",
    "brute-force": "hunt-brute-force", "captcha": "hunt-captcha-bypass",
    "forgot-password": "hunt-forgot-password",
    "password-reset": "hunt-forgot-password",
    "subdomain-takeover": "hunt-subdomain", "subdomain": "hunt-subdomain",
    "shadow-api": "hunt-shadow-api", "api-misconfig": "hunt-api-misconfig",
    "source-leak": "hunt-source-leak", "info-disclosure": "hunt-source-leak",
    "information-disclosure": "hunt-source-leak",
    "sensitive-file": "hunt-source-leak", "k8s": "hunt-k8s",
    "kubernetes": "hunt-k8s", "ldap": "hunt-ldap", "ntlm": "hunt-ntlm-info",
    "cloud-misconfig": "hunt-cloud-misconfig",
    "cloud": "hunt-cloud-misconfig", "llm": "hunt-llm-ai", "ai": "hunt-llm-ai",
    "rag": "hunt-rag-vector", "vector": "hunt-rag-vector",
    "spa-api": "hunt-spa-api", "misc": "hunt-misc",
    "exceptional": "hunt-exceptional-conditions",
    "broken-access-control": "hunt-idor", "bac": "hunt-auth-bypass",
}

# keyword rules over endpoint+tech+signal+class text: (pattern, skills, why)
RULES = [
    (r"graphql|/gql\b", ["hunt-graphql", "graphql-audit"], "GraphQL surface"),
    (r"fintech|payment|billing|checkout|banking", ["hunt-fintech-graphql", "hunt-business-logic"], "money movement"),
    (r"__next|next\.?js|nextjs", ["hunt-nextjs", "hunt-spa-api"], "Next.js"),
    (r"\breact\b|angular|vue\.?js|\bspa\b", ["hunt-spa-api", "hunt-dom"], "SPA frontend"),
    (r"laravel|artisan", ["hunt-laravel"], "Laravel"),
    (r"spring|actuator|springboot", ["hunt-springboot"], "Spring"),
    (r"asp\.?net|dotnet|iis\b|umbraco|sitecore", ["hunt-aspnet"], "ASP.NET"),
    (r"node\.?js|express\b|fastify|koa\b", ["hunt-nodejs"], "Node.js"),
    (r"\bgrpc\b|protobuf", ["hunt-grpc"], "gRPC"),
    (r"websocket|socket\.io|wss://", ["hunt-websocket"], "WebSocket"),
    (r"\bjwt\b|json web token", ["hunt-jwt-crypto"], "JWT"),
    (r"\bsaml\b", ["hunt-saml", "hunt-oauth"], "SAML"),
    (r"oauth|oidc|openid|\bsso\b|single sign-on", ["hunt-oauth"], "OAuth/SSO"),
    (r"\bokta\b", ["okta-attack", "hunt-oauth"], "Okta"),
    (r"entra|microsoft 365|\bm365\b|azure ad", ["m365-entra-attack"], "Entra/M365"),
    (r"sharepoint|onedrive", ["hunt-sharepoint"], "SharePoint"),
    (r"\baws\b|amazonaws|\bs3\b|\bgcp\b|\bazure\b|\biam\b|cloudfront",
     ["hunt-cloud-misconfig", "cloud-pentest", "cloud-iam-deep"], "cloud surface"),
    (r"kubernetes|\bk8s\b", ["hunt-k8s"], "Kubernetes"),
    (r"vmware|vcenter|esxi", ["vmware-vcenter-attack"], "VMware"),
    (r"\bvpn\b|fortinet|fortios|pulse secure|globalprotect|citrix gateway",
     ["enterprise-vpn-attack"], "VPN appliance"),
    (r"android|\bapk\b|com\.android", ["apk-redteam-pipeline", "mobile-pentest"], "Android"),
    (r"\bios\b|\bipa\b|swift app", ["ios-redteam-pipeline", "mobile-pentest"], "iOS"),
    (r"web3|solidity|smart contract|\bevm\b|ethereum", ["web3-audit"], "Web3"),
    (r"\bllm\b|chatgpt|prompt injection|rag\b|embedding|vector (db|search)",
     ["hunt-llm-ai", "hunt-rag-vector", "llm-redteam"], "LLM/RAG surface"),
    (r"mcp server|model context protocol", ["mcp-server-audit", "hunt-llm-ai"], "MCP server"),
    (r"ai agent|agentic", ["agentic-app-audit", "hunt-llm-ai"], "agentic app"),
    (r"cicd|ci/cd|github actions|jenkins|gitlab ci|supply chain",
     ["cicd-security", "hunt-cicd", "supply-chain-attack-recon"], "CI/CD"),
    (r"upload|multipart|presigned|attachment", ["hunt-file-upload"], "file upload"),
    (r"race condition|coupon|double[- ]spend|idempotency key abuse",
     ["hunt-race-condition"], "race/state duplication"),
    (r"subdomain|\btakeover\b", ["hunt-subdomain"], "subdomain"),
    (r"js bundle|javascript bundle|source ?map|\.js\.map|webpack chunks?",
     ["jsmax", "hunt-source-leak"], "JS-heavy surface"),
    (r"credential|api[ _-]?key exposed|secret leak|leaked key",
     ["credential-attack", "hunt-source-leak"], "credential exposure"),
    (r"\bpii\b|personal data|ssn|passport", ["pii-hunter"], "PII"),
    (r"shadow api|undocumented api|internal api", ["hunt-shadow-api"], "shadow API"),
]

# phase -> supporting skills (appended after primary+rule matches)
PHASE_SKILLS = {
    "recon": ["recon-scope-triage", "web2-recon"],
    "validate": ["triage-validation", "evidence-hygiene"],
    "chain": ["bug-chaining"],
    "report": ["report-writing", "redteam-report-template"],
    "identity": ["hunt-session"],
    "appintel": ["web2-vuln-classes"],
    "hunt": [],
}

# skill -> operator command shortcut (emitted only if the file exists)
ES_COMMANDS = {
    "recon-scope-triage": "es-scope",
    "web2-recon": "es-recon",
    "hunt-dispatch": "es-hunt",
    "triage-validation": "es-triage",
    "evidence-hygiene": "es-validate",
    "report-writing": "es-report",
    "bug-chaining": "es-chain",
    "web3-audit": "es-web3-audit",
    "credential-attack": "es-token-scan",
    "osint-methodology": "es-intel",
}


def normalize_class_name(name: str) -> str:
    key = str(name or "").strip().lower()
    if key.startswith("hunt-"):
        key = key[5:]
    return " ".join(key.replace("_", " ").replace("-", " ").split()).replace(" ", "-")


def skill_exists(name: str, skills_root: str = SKILLS_ROOT) -> bool:
    return os.path.isfile(os.path.join(skills_root, name, "SKILL.md"))


def es_command(name: str, commands_root: str = COMMANDS_ROOT) -> str | None:
    cmd = ES_COMMANDS.get(name)
    if cmd and os.path.isfile(os.path.join(commands_root, f"{cmd}.md")):
        return f"/{cmd}"
    return None


def pick(*, vuln_class: str = "", skill_hint: str = "", endpoint: str = "",
         tech=(), signal: str = "", phase: str = "hunt", platform: str = "",
         limit: int = 4, skills_root: str = SKILLS_ROOT,
         commands_root: str = COMMANDS_ROOT) -> list[dict]:
    """Ranked skill picks for one CSO task. Primary first, then rule
    matches, then phase skills; deduped and existence-checked."""
    if isinstance(tech, str):
        tech = [tech]
    picked: list[dict] = []
    seen: set[str] = set()

    def add(name: str, why: str, primary: bool = False):
        if name in seen:
            return
        seen.add(name)
        if not skill_exists(name, skills_root):
            return
        picked.append({
            "skill": name,
            "path": f"skills/{name}/SKILL.md",
            "why": why,
            "primary": primary,
            "command": es_command(name, commands_root),
        })

    # 1. primary: explicit lead skill wins, else class mapping
    if skill_hint:
        add(skill_hint, f"lead skill (pinned by CSO/board)", primary=True)
    canon = normalize_class_name(vuln_class)
    if canon in PRIMARY:
        add(PRIMARY[canon], f"primary class skill for '{vuln_class}'", primary=True)
    elif vuln_class and normalize_class_name(vuln_class) not in PRIMARY:
        guess = f"hunt-{normalize_class_name(vuln_class)}"
        if skill_exists(guess, skills_root):
            add(guess, f"primary class skill for '{vuln_class}'", primary=True)

    # 2. keyword rules over endpoint/tech/signal/class text
    haystack = " ".join([endpoint or "", signal or "", vuln_class or "",
                         *[str(t) for t in tech or ()]])
    for pattern, skills, why in RULES:
        if re.search(pattern, haystack, re.I):
            for s in skills:
                add(s, f"{why} (matched in endpoint/tech/signal)")

    # 3. phase/platform skills
    for s in PHASE_SKILLS.get(phase or "hunt", []):
        add(s, f"{phase} phase skill")
    if (platform or "").lower() == "bugcrowd":
        add("bugcrowd-reporting", "Bugcrowd platform reporting")

    return picked[:max(0, limit)]


def main(argv: list[str] | None = None) -> int:
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        description="Skill picker — inbuilt skills for one bb-stack task (deterministic).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("pick", help="pick skills for a task")
    pp.add_argument("--class", dest="vuln_class", default="", help="vuln class, e.g. idor")
    pp.add_argument("--skill", default="", help="lead's hunt-* skill (pins primary)")
    pp.add_argument("--endpoint", default="", help="endpoint/URL under test")
    pp.add_argument("--tech", action="append", default=[],
                    help="observed technology (repeatable or comma-separated)")
    pp.add_argument("--signal", default="", help="lead signal text")
    pp.add_argument("--phase", default="hunt",
                    choices=["recon", "hunt", "validate", "chain", "report",
                             "identity", "appintel"])
    pp.add_argument("--platform", default="", help="e.g. bugcrowd, hackerone")
    pp.add_argument("--limit", type=int, default=4)
    pp.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args(argv)

    tech = []
    for t in args.tech:
        tech += [p.strip() for p in str(t).split(",") if p.strip()]
    picks = pick(vuln_class=args.vuln_class, skill_hint=args.skill,
                 endpoint=args.endpoint, tech=tech, signal=args.signal,
                 phase=args.phase, platform=args.platform, limit=args.limit)
    if args.as_json:
        print(json.dumps(picks, indent=2))
    else:
        if not picks:
            print("(no inbuilt skill matched — task proceeds on class knowledge only)")
        for p in picks:
            cmd = f"  ({p['command']})" if p["command"] else ""
            print(f"{p['skill']}  {p['path']}  {p['why']}{cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
