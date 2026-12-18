"""bb-stack skill wiring: router skill, department agents, entry commands.

The /bb-stack (alias /bugbounty) Command Center is only real if every piece
it routes to actually exists and is registered: skill file + references,
bb-* agents in bughunter/agents AND in .claude-plugin/plugin.json, and the
two command files. These tests pin that graph plus the load-bearing rules
(scope outside the model, deterministic gate, no submit, injected-not-
retrieved RAG, no secrets in state) so a silent edit cannot orphan an agent
or drop a gate.
"""

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO / "skills" / "bb-stack"
AGENTS = REPO / "bughunter" / "agents"
PLUGIN = REPO / ".claude-plugin" / "plugin.json"

NEW_AGENTS = [
    "bb-cso.md",
    "bb-prompt-engineer.md",
    "bb-blue.md",
    "bb-qa.md",
    "bb-identity.md",
    "bb-appintel.md",
]

# The company roster: executive, management, team lead, then one employee per
# priority vulnerability class. Each employee names the hunt-* skill it works.
ORG_AGENTS = [
    "bb-ceo.md",
    "bb-manager.md",
    "bb-teamlead.md",
]

SPECIALIST_AGENTS = [
    "bb-spec-ssrf.md",
    "bb-spec-csrf.md",
    "bb-spec-idor.md",
    "bb-spec-ato.md",
    "bb-spec-xss.md",
    "bb-spec-sqli.md",
    "bb-spec-race.md",
    "bb-spec-logic.md",
    "bb-spec-apimisconfig.md",
    "bb-spec-chain.md",
]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_skill_exists_with_matching_name():
    skill = SKILL_DIR / "SKILL.md"
    assert skill.is_file()
    m = re.search(r"(?m)^name:\s*(\S+)\s*$", _read(skill))
    assert m and m.group(1) == "bb-stack", "skill name must match its directory"


def test_skill_references_exist():
    for ref in (
        "references/departments.md",
        "references/task-prompt-template.md",
        "references/state-schemas.md",
    ):
        assert (SKILL_DIR / ref).is_file(), f"missing {ref}"


def test_skill_carries_load_bearing_rules():
    text = _read(SKILL_DIR / "SKILL.md")
    # scope resolved once, outside the model
    assert "scope_checker.py" in text and "--explain" in text
    # deterministic gate is the promotion path
    assert "verifier.py check" in text and "--require-proof" in text
    # finder never last word / independent challenge
    for gate in ("bb-adversary", "bb-blue", "bb-qa", "bb-evidence-auditor"):
        assert gate in text, f"gate {gate} dropped from skill"
    # claim-specific deterministic proof contracts
    assert "proof_contracts" in text
    # human submit only
    assert "No submit, ever" in text
    # RAG: injected upstream, never retrieved by the stack
    assert "injected" in text.lower()
    assert "never quer" in text.lower() or "never retrie" in text.lower()


def test_state_schema_forbids_secrets_and_retrieval():
    text = _read(SKILL_DIR / "references" / "state-schemas.md").lower()
    for forbidden in ("password", "cookie", "otp", "api token"):
        assert forbidden in text, f"forbidden-field list lost '{forbidden}'"
    assert "bb-stack.json" in text
    assert "injected-with-request" in text
    # hardening records: per-asset scope decisions, negative knowledge,
    # discovery-graph relations, lead state machine
    for token in ("scope_decisions", "negative_knowledge", "discovered_from",
                  "state machine", "confidence_factors", "new_leads_history",
                  "single_model_run", "vault_ref", "token_meta", "account_provisioning"):
        assert token in text, f"state schema lost '{token}'"


def test_evidence_auditor_is_read_only_by_role():
    """The Evidence Auditor runs no live tests and writes nothing — but that is
    a ROLE duty stated in its body, not a withheld tool.

    Withholding tools is deliberately not used: an agent whose `tools:` allowlist
    fails to bind spawns with no tools at all, can only emit text, and (on a
    provider without Anthropic's tool format) leaks raw native tool syntax the
    harness reads as zero tool calls. Observed 2026-12-16. Full tool access is
    the working configuration; the restraint lives in the task contract.
    """
    text = _read(REPO / "bughunter" / "agents" / "bb-evidence-auditor.md")
    low = text.lower()
    assert "read-only" in low or "read only" in low, "Evidence Auditor must be documented read-only"
    assert not re.search(r"(?m)^tools:", text), "no tools allowlist — full access, restraint by role"
    assert not re.search(r"(?m)^model:", text), "no model pin — inherit the session model"


def test_bb_stack_in_core_pack():
    core = _read(REPO / "bughunter" / "packs" / "core.txt")
    lines = [l.strip() for l in core.splitlines()]
    assert "bb-stack" in lines, "router skill must be in the always-on core pack"


def test_challenger_model_independence_is_documented():
    """Challenger independence used to be enforced by pinning a different model
    per agent. Model pins are gone: the local proxy does not list the Anthropic
    ids and hygiene is carried by role separation instead. The skill must say so,
    and receipts must still flag `single_model_run` when one model played all
    roles, so the weaker evidence is never silently presented as independent.
    """
    skill = _read(SKILL_DIR / "SKILL.md").lower()
    assert "single_model_run" in skill, "receipt must flag single-model runs"
    assert "challenger" in skill and "independent" in skill, "challenger independence must stay documented"
    for role in ("bb-adversary", "bb-blue", "bb-qa", "bb-evidence-auditor"):
        text = _read(REPO / "bughunter" / "agents" / f"{role}.md")
        assert not re.search(r"(?m)^model:", text), f"{role}: no model pin (inherit session model)"
        assert "independent" in text.lower() or "disprove" in text.lower(), (
            f"{role}: must state its adversarial independence")


def test_model_routing_section_is_tier_based_not_id_based():
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "Model routing" in skill and "bb-stale-manager" in skill
    assert "agent_lifecycle.py check" in skill
    assert "Haiku" in skill and "Opus" in skill, "tiers stay documented even when unpinned"


def test_skill_has_stop_condition_and_mandatory_rule():
    text = _read(SKILL_DIR / "SKILL.md")
    low = text.lower()
    assert "2 consecutive" in low and "90%" in text
    assert "mandatory" in low
    assert "single_model_run" in low
    # verifier-first pre-gate precedes adversary in stage 5
    assert low.index("bundle pre-gate") < low.index("bb-adversary` tries")


def test_manifest_counts_match_reality():
    n_skills = len([d for d in (REPO / "skills").iterdir() if d.is_dir()])
    n_cmds = len([f for f in (REPO / "commands").glob("*.md")
                  if f.name != "README.md"])
    for manifest in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
        text = _read(REPO / manifest)
        assert f"{n_skills} skills" in text, f"{manifest} skill count stale"
        assert f"{n_cmds} slash commands" in text, f"{manifest} command count stale"
    readme = _read(REPO / "README.md")
    assert f"{n_skills} skills" in readme and f"{n_cmds} slash commands" in readme
    # both harness MCP configs launch both servers from their plugin root
    for manifest, prefix in ((".claude-plugin/plugin.json", "${CLAUDE_PLUGIN_ROOT}/"),
                             ("mcp_config.json", "${PLUGIN_ROOT}/")):
        servers = json.loads(_read(REPO / manifest))["mcpServers"]
        for name, rel in (("hackerone", "mcp/hackerone/server.py"),
                          ("bughunter", "bughunter/mcp/bughunter-mcp/server.py")):
            assert name in servers, f"{manifest} missing MCP server {name}"
            assert servers[name]["args"][-1] == prefix + rel


def test_skill_picker_wired_into_prompts():
    template = _read(SKILL_DIR / "references" / "task-prompt-template.md")
    assert "5b. Skills to load" in template
    engineer = _read(REPO / "bughunter" / "agents" / "bb-prompt-engineer.md")
    assert "skill_picker" in engineer
    specialist = _read(REPO / "bughunter" / "agents" / "bb-specialist.md")
    assert "5b" in specialist
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "skill_picker.py pick" in skill


def test_background_dispatch_wiring():
    template = _read(SKILL_DIR / "references" / "task-prompt-template.md")
    assert "BACKGROUND WORKER DISPATCH" in template
    specialist = _read(REPO / "bughunter" / "agents" / "bb-specialist.md")
    assert "background worker" in specialist.lower()
    assert "prompt_file_missing" in specialist
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "background" in skill.lower()
    assert "dispatch artifact" in skill
    engineer = _read(REPO / "bughunter" / "agents" / "bb-prompt-engineer.md")
    assert "dispatch artifact" in engineer.lower()


def test_agent_bodies_reference_real_agents_and_skills():
    # every bb-* token in agent bodies must resolve (catches bb-spec-web3-style
    # dispatch to nonexistent employees)
    for path in sorted(AGENTS.glob("bb-*.md")):
        text = _read(path)
        for token in sorted(set(re.findall(r"bb-[a-z][a-z0-9-]*", text))):
            if token.endswith("-"):
                continue
            assert (AGENTS / f"{token}.md").is_file() or (
                REPO / "skills" / token
            ).is_dir(), f"{path.name} references unknown {token}"


def test_single_level1_seat():
    ceo = _read(AGENTS / "bb-ceo.md")
    assert "duplicate_level1_seat" in ceo, "bb-ceo must be an alias stub, not a second boss"
    cso = _read(AGENTS / "bb-cso.md")
    assert "explicit tool allowlist" not in cso, "bb-cso still claims allowlists that do not bind"
    departments = _read(SKILL_DIR / "references" / "departments.md")
    assert "`report.md` + `validation.json`" not in departments
    assert "by construction: no bash" not in _read(
        AGENTS / "bb-evidence-auditor.md"), "auditor must not claim constructed read-only"


def test_hierarchy_recon_accounts_validator_policy_flow():
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "Stage 1b" in skill and "one fast" in skill.lower()
    assert "Stage 1c" in skill and "auth leads" in skill.lower()
    assert "bb-validator" in skill
    assert "bounty recommendation" in skill.lower()
    manager = _read(REPO / "bughunter" / "agents" / "bb-manager.md")
    assert "One fast recon pass" in manager
    assert "Provision accounts BEFORE" in manager
    assert "bb-validator" in manager
    validator = REPO / "bughunter" / "agents" / "bb-validator.md"
    assert validator.is_file()
    agents = json.loads(_read(PLUGIN))["agents"]
    assert "./bughunter/agents/bb-validator.md" in agents
    cso = _read(REPO / "bughunter" / "agents" / "bb-cso.md")
    assert "bounty recommendation" in cso.lower()
    assert "payable-likely" in cso
    # policy source is wired in Stage 1, hashed in state; absent ⇒ policy_unknown
    assert "program_policy_sha256" in skill and "policy_unknown" in skill
    assert "program_policy_sha256" in _read(
        SKILL_DIR / "references" / "state-schemas.md")
    # single runtime prompt author (Team Lead); Prompt Engineer maintains machinery
    assert "(or Prompt Engineer)" not in skill
    assert "not a second runtime prompt author" in skill
    # Validator assigns challengers to the Manager; never assumes nested spawning
    vtext = _read(REPO / "bughunter" / "agents" / "bb-validator.md")
    assert "challenger_assignments" in vtext
    assert "invoke staff agents" not in vtext
    # scout auth evidence is tri-state; unknown defaults to provisioning
    scout = _read(REPO / "bughunter" / "agents" / "bb-scout.md")
    assert "leads_by_auth_evidence" in scout
    assert "never treat `unknown` as unauthenticated" in manager


def test_operator_god_specialist_cap_and_scope_precedence():
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "the operator (user) is GOD" in skill
    assert "at most 2 `bb-spec-*` specialized agents" in skill
    assert "exclusion always wins" in skill
    assert "absent from the out-of-scope" in skill and "IN scope" in skill
    assert "--scope-mode denylist" in skill
    cso = _read(REPO / "bughunter" / "agents" / "bb-cso.md")
    assert "operator (user) is GOD" in cso
    assert "max 2" in cso
    manager = _read(REPO / "bughunter" / "agents" / "bb-manager.md")
    assert "max 2 `bb-spec-*` specialists at any moment" in manager
    schema = _read(SKILL_DIR / "references" / "state-schemas.md")
    assert '"specialist_cap": 2' in schema
    assert '"scope_mode": "denylist"' in schema
    assert "explicit exclusion" in schema and "always wins" in schema
    assert "absent\nfrom the out-of-scope list is in scope" in schema.replace("  ", " ") or \
        "absent" in schema and "is in scope" in schema
    command = _read(REPO / "commands" / "bb-stack.md")
    assert "2 specialized (`bb-spec-*`) agents at a time" in command
    assert "default 2" in command


def test_email_question_rule10_wait_for_gmail_reply():
    """Rule 10: operator questions go out by email (Manager = sole sender,
    Q-ID subject), the task parks in pending_questions, and the stack waits
    for the operator's Gmail reply — polled each iteration, consumed once,
    sender-allowlisted, secret-looking answers never stored in state."""
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "Operator questions travel by email reply" in skill
    assert "bb-stack question [<Q-ID>]" in skill
    assert "pending_questions[]" in skill
    assert "question_pending" in skill
    assert "awaiting_reply" in skill and "superseded" in skill
    assert "answer_sha256" in skill
    assert "never guess an answer" in skill
    # CAPTCHA/live gates stay interactive; email is the async default
    assert "still answer live in-session" in skill
    schema = _read(SKILL_DIR / "references" / "state-schemas.md")
    assert '"pending_questions"' in schema
    assert "answer_sha256" in schema and "awaiting_reply|answered|superseded" in schema
    assert "Operator questions — `pending_questions[]`" in schema
    template = _read(SKILL_DIR / "references" / "task-prompt-template.md")
    assert "question_pending:email" in template
    manager = _read(REPO / "bughunter" / "agents" / "bb-manager.md")
    assert "poll" in manager.lower() and "pending_questions" in manager
    assert '"pending_questions": [{"q_id"' in manager.replace("\n", " ").replace("  ", " ") or \
        '"pending_questions"' in manager
    assert "question_pending" in manager
    assert "scoped strictly to Rule-10 question send/poll" in manager
    cso = _read(REPO / "bughunter" / "agents" / "bb-cso.md")
    assert "pending_questions" in cso and "sole sender" in cso
    assert "Never" in cso and "guess an operator answer" in cso


def test_rule11_captcha_otp_tunnel_and_alias_registry():
    """Rule 11: CAPTCHA/operator-held OTPs go through a loopback Cloudflare
    tunnel handoff (human solves, OTP memory-only single-use, tunnel dies
    after); program aliases persist in the gitignored operator registry
    for reuse across hunts — passwords/OTPs never stored there."""
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "CAPTCHA/OTP gates are solved by the operator through a tunnel" in skill
    assert "cloudflared tunnel --protocol http2" in skill
    assert "memory-only in the handoff server" in skill
    assert "5-min TTL, single-use" in skill
    assert "operator_aliases.json" in skill
    assert "No vision-model or auto solving" in skill
    schema = _read(SKILL_DIR / "references" / "state-schemas.md")
    assert "Operator alias registry" in schema
    assert '"alias_ref"' in schema
    assert '"program": "hackerone"' in schema
    assert "Never stored here" in schema
    template = _read(SKILL_DIR / "references" / "task-prompt-template.md")
    assert "Tunnel handoff (Rule 11)" in template
    assert "handoff:otp_tunnel" in template
    identity = _read(REPO / "bughunter" / "agents" / "bb-identity.md")
    assert "operator_aliases.json" in identity
    assert "Rule-11 tunnel page" in identity
    assert "memory-only" in identity
    manager = _read(REPO / "bughunter" / "agents" / "bb-manager.md")
    assert "operator_aliases.json" in manager
    assert "Rule-11 tunnel handoff" in manager


def test_writer_never_writes_validation_json():
    text = _read(REPO / "bughunter" / "agents" / "bb-writer.md")
    assert "never write" in text.replace("\n", " ").lower()


def test_temp_folder_cleanup_documentation():
    """Verify Stage 7b Cleanup is documented in SKILL.md and behaves correctly.

    This test confirms the cleanup instruction exists and describes the
    expected behavior — the actual `rm -rf` execution is performed by the
    OpenCode harness when Stage 7b runs before Stage 8 Persist.
    """
    skill = _read(SKILL_DIR / "SKILL.md")
    assert "Stage 7b — Cleanup" in skill, "Stage 7b Cleanup not documented in SKILL.md"
    assert "hunt-tmp" in skill, "hunt-tmp temp folder not referenced in skill"
    assert "retain-tmp" in skill, "retain-tmp operator override not documented"
    assert "rm -rf" in skill or "remove" in skill.lower(), "cleanup command not described"
    # Verify cleanup does not touch state/lead/findings
    assert "recon/<target>/bb-stack/outputs" in skill, "cleanup must not touch bb-stack/outputs"
    assert "recon/<target>/policy.md" in skill, "cleanup must not remove stored policy"


def test_proof_contracts_reference_exists():
    ref = SKILL_DIR / "references" / "proof-contracts.md"
    assert ref.is_file()
    text = _read(ref)
    for contract in ("bola_v1", "ssrf_v1", "business_logic_v1", "generic_v1"):
        assert contract in text, f"proof-contracts.md lost {contract}"


def test_new_agents_exist_and_are_wellformed():
    for name in NEW_AGENTS + ORG_AGENTS + SPECIALIST_AGENTS:
        path = AGENTS / name
        assert path.is_file(), f"missing agent {name}"
        text = _read(path)
        assert text.startswith("---\n"), f"{name}: frontmatter must open the file"
        assert re.search(r"(?m)^name:\s*\S+\s*$", text), f"{name}: missing name"
        assert re.search(r"(?m)^description:.*\S", text), f"{name}: missing description"
        # No tools allowlist: full access is inherited from the session. No model
        # pin: the proxy does not list the Anthropic ids (see
        # test_evidence_auditor_is_read_only_by_role for the full rationale).
        assert not re.search(r"(?m)^tools:", text), f"{name}: drop the tools allowlist"
        assert not re.search(r"(?m)^model:", text), f"{name}: drop the model pin"


def test_all_bb_agents_registered_in_plugin():
    data = json.loads(_read(PLUGIN))
    registered = {Path(p).name for p in data.get("agents", [])}
    for path in sorted(AGENTS.glob("bb-*.md")):
        assert path.name in registered, f"{path.name} not in plugin.json agents"
    for name in NEW_AGENTS:
        assert name in registered, f"{name} missing from plugin.json"


def test_identity_agent_never_persists_secrets():
    text = _read(AGENTS / "bb-identity.md").lower()
    assert "never store" in text
    for secret in ("password", "cookie", "otp"):
        assert secret in text, f"bb-identity must name forbidden secret: {secret}"
    # human gates are handoffs, not bypass targets
    assert "captcha" in text and "never bypass" in text
    # email OTP: read once via the configured email MCP, never persisted;
    # no email MCP -> explicit handoff instead of a silent stall
    assert "email mcp" in text and "email otp" in text
    assert "handoff:email_otp" in text
    assert "never written down" in text
    # token vault: session material only in the gitignored per-role vault,
    # CAPTCHA notifies the operator with portal + exact action
    assert "vault" in text and "sessions/<role>.env" in text
    assert "handoff:captcha" in text and "notify" in text


def test_entry_commands_exist_and_match_filenames():
    for cmd in ("bb-stack", "bugbounty", "bbstack", "bbstack-agents"):
        path = REPO / "commands" / f"{cmd}.md"
        assert path.is_file(), f"missing commands/{cmd}.md"
        m = re.search(r"(?m)^name:\s*(\S+)\s*$", _read(path))
        assert not m or m.group(1) == cmd, f"{cmd}.md declares wrong name"


def test_departments_references_point_at_real_agents():
    text = _read(SKILL_DIR / "references" / "departments.md")
    text += _read(SKILL_DIR / "SKILL.md")
    for token in sorted(set(re.findall(r"bb-[a-z][a-z-]+", text))):
        # wildcard spellings like bb-* / bb-*.md are globs, not agents
        if token.endswith("-") or "*" in token:
            continue
        # skill names (bb-stack, bb-agent-stack) resolve to skill dirs,
        # agent names resolve to bughunter/agents/<token>.md
        assert (AGENTS / f"{token}.md").is_file() or (
            REPO / "skills" / token
        ).is_dir(), (
            f"{token} referenced by bb-stack skill but neither agent nor skill exists"
        )
