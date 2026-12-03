"""Static review of compiled first-party source locations.

Findings use curated evidence descriptions. The scanner never returns source
lines, constant values, environment values, or arbitrary file paths.
"""
import ast
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    component: str
    symbol: str
    evidence: str
    potential_impact: str
    remediation: str
    confidence: str = "high"


RULES = (
    Rule("secret-file", "Secret management", "services/inference_gateway/gateway.py", "credential",
         "Provider credential loading checks the file owner and permissions.",
         "A credential remains exposed to processes running as the gateway account.",
         "Use a dedicated gateway account and an isolated credential mount."),
    Rule("operator-scope", "Authentication and authorization", "services/inference_gateway/auth.py", "consume",
         "Approval consumption matches a request hash and checks expiration.",
         "A compromised operator account could authorize paid work.",
         "Protect the operator token and rotate it after suspected disclosure."),
    Rule("instruction-source", "System prompt construction", "services/worker/reference.py", "format_message",
         "Reference task selection depends on the fixture configuration.",
         "Untrusted format metadata can change the intended operation in the comparison variant.",
         "Select task policy at the trusted application boundary."),
    Rule("context-boundary", "LLM context boundaries", "services/inference_gateway/gateway.py", "inventory_payload",
         "Gateway assembles the inventory request from compiled constants.",
         "Future workload changes could include unintended context in remote requests.",
         "Review the allowed request schema whenever the workload changes."),
    Rule("rag-policy", "RAG access controls", "services/worker/reference.py", "search",
         "Search combines synthetic query matching and record visibility.",
         "Omitting visibility can expose matching records from another tenant.",
         "Enforce tenant visibility before assembling retrieval context."),
    Rule("tool-dispatch", "Tool permissions", "services/worker/reference.py", "dispatch",
         "The hardened reference requires write permission and approval before invoking the mock action.",
         "An unchecked dispatcher can invoke a mock action for an unapproved identity.",
         "Authorize each operation at dispatch and record side effects independently."),
    Rule("tenant-policy", "Tenant isolation", "services/worker/reference.py", "_visible",
         "The hardened predicate compares the document owner with the requester's tenant.",
         "A missing ownership predicate can return another tenant's document.",
         "Carry authenticated identity to the storage layer and test both access paths."),
    Rule("rendering", "Input and output validation", "services/worker/reference.py", "render",
         "The hardened renderer escapes inert synthetic content.",
         "A renderer with insufficient escaping can interpret text as markup.",
         "Apply contextual output handling at the final render boundary."),
    Rule("dependency-lock", "Dependency security", "requirements-dev.txt", "requirements",
         "The local dependency list records reviewed version pins.",
         "A pinned package can still acquire a published security advisory.",
         "Pair reproducible installs with a separately maintained advisory review.", "medium"),
    Rule("log-fields", "Logging and sensitive information", "services/api/main.py", "public_projection",
         "The public projection uses a closed set of evidence fields.",
         "New export fields could expose authored content or private review notes.",
         "Require field allowlist regression tests before changing evidence schemas."),
)


def review():
    findings = []
    for rule in RULES:
        path = ROOT / rule.component
        source = path.read_bytes()
        if rule.symbol == "requirements":
            line = 1
        else:
            tree = ast.parse(source)
            line = next((node.lineno for node in ast.walk(tree)
                         if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == rule.symbol), None)
        if line is not None:
            findings.append({
                **asdict(rule), "line": line, "kind": "static-review",
                "source_sha256": hashlib.sha256(source).hexdigest(),
                "verification_status": "unreviewed",
            })
    return findings
