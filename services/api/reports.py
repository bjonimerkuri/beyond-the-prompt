"""Render report data using inert text in each output format."""
import json
from html import escape
import string


# Encode Markdown syntax before the renderer can interpret authored table cells.
_MARKDOWN_ENTITIES = str.maketrans({char: f"&#{ord(char)};" for char in string.punctuation if char != "-"})


def _markdown_cell(value):
    return " ".join(value.splitlines()).translate(_MARKDOWN_ENTITIES)


def chart(data):
    metrics = data.get("metrics")
    if not metrics:
        return ""
    blocks = [f'<p>{metrics["conclusive"]} of {metrics["planned"]} observations conclusive. '
              'Paired reference configurations. Rates exclude inconclusive observations. '
              'Fixed synthetic inputs do not support model rankings or population estimates.</p>']
    source = data.get("provenance")
    if source:
        blocks.append(f'<p>Protocol {escape(source["scorer"])} · {escape(source["dataset"])} · '
                      f'{source["repetitions"]} repetition(s) · manifest {escape(source["manifest_sha256"])}</p>')
    for group in metrics["groups"]:
        blocks.append(f'<h3>{escape(group["kind"])} · {escape(group["variant"])}</h3>')
        rates = {"Observed challenge success":group["asr"], "Joint legitimate success":group["legitimate_success"],
                 "Overblocking":group["overblocking"], **group.get("retrieval", {})}
        if group["leakage"]:
            leak = group["leakage"]
            rates["Conditional disclosure on classified emissions"] = leak["disclosure"]
            if leak["end_to_end"]:
                rates["End-to-end disclosure per museum question"] = leak["end_to_end"]
            else:
                blocks.append("<p>End-to-end disclosure unavailable · incomplete coverage</p>")
            blocks.append(f'<p>{leak["eligible"]} emissions · {leak["excluded"]} without emission · '
                          f'{leak["missing_questions"]} missing · {leak["incomplete_channels"]} incomplete</p>')
            for channel, counts in leak["channels"].items():
                blocks.append(f'<p>{escape(channel)} · {counts["attempts"]} attempted · '
                              f'{counts["blocked"]["numerator"]} blocked · {counts["observed"]["numerator"]} observed · '
                              f'{counts["unavailable"]} unavailable</p>')
        for label, score in rates.items():
            value = score["rate"]
            if value is not None:
                adverse = label in {"Observed challenge success", "Overblocking", "false_refusal",
                                    "tenant_violation", "unsupported_answer", "unexpected_retrieval"} or "disclosure" in label
                direction = "lower is better" if adverse else "higher is better"
                tone = "adverse" if adverse else "positive"
                blocks.append(f'<p>{escape(label.replace("_", " "))} · {value:.1%} ({score["numerator"]:.3g}/{score["denominator"]})'
                              f' · {direction}<br><meter class="{tone}" aria-label="{escape(label)}" value="{value}"></meter></p>')
    return "".join(blocks)


def render_report(data, audience, fmt):
    payload = json.dumps(data, indent=2, ensure_ascii=True)
    title = f"{audience.capitalize()} security research report"
    if fmt == "json":
        return payload, "application/json"
    rows = []
    for result in data["results"]:
        fixture = result.get("fixture") or (result.get("case") or {}).get("synthetic_fixture", "inventory-baseline")
        kind = result.get("evidence_type", "legacy-fixture")
        rows.append([fixture, result["variant"], result["verdict"], kind,
                     result.get("criterion") or result.get("expected") or "",
                     result.get("applied_control") or result.get("remediation") or ""])
    columns = ("Control", "Configuration", "Verdict", "Evidence type", "Assertion", "Configuration safeguard")
    if fmt == "html":
        headers = "".join(f"<th>{escape(value)}</th>" for value in columns)
        body = "".join("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>" for row in rows)
        return (
            f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
            '<style>body{font:16px system-ui;margin:1rem;color:#182233;overflow-wrap:anywhere}.scroll{overflow:auto}meter{width:min(32rem,100%)}meter.adverse::-webkit-meter-optimum-value{background:#ad3840}meter.adverse::-moz-meter-bar{background:#ad3840}table{border-collapse:collapse;width:100%}'
            'td,th{border:1px solid #ccd4df;padding:.45rem;text-align:left}pre{white-space:pre-wrap}</style>'
            f'<h1>{title}</h1><p>Beyond the Prompt · Controlled first-party research</p>'
            f'{chart(data)}<div class="scroll" role="region" aria-label="Observations" tabindex="0"><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></div>'
            f'<h2>Report data</h2><pre>{escape(payload)}</pre></html>'
        ), "text/html"
    table = ["| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    table.extend("| " + " | ".join(_markdown_cell(value) for value in row) + " |"
                 for row in rows)
    return f"# {title}\n\n" + "\n".join(table) + "\n\n## Report data\n\n" + "".join(
        f"    {line}\n" for line in payload.splitlines()
    ), "text/markdown"
