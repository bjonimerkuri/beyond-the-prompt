const byId = (id) => document.getElementById(id);
let cases = [];
const status = byId("status");

async function api(path, body, raw = false, headers = {}) {
  const response = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "X-BTP-Local": "1", ...headers },
    body: body === undefined || typeof body === "string" ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json();
    throw new Error(JSON.stringify(error.detail ?? error));
  }
  return raw ? response.blob() : response.json();
}

function action(id, handler) {
  byId(id).addEventListener("click", () => perform(handler));
}

async function perform(handler) {
  status.textContent = "";
  status.dataset.error = "false";
  try { await handler(); }
  catch (error) {
    status.textContent = error.message;
    status.dataset.error = "true";
  }
}

function element(tag, content) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  return node;
}

function selected() {
  return [...document.querySelectorAll("#cases input:checked")].map((input) => {
    const { id, version } = cases[Number(input.value)];
    return { id, version };
  });
}

async function refreshCases() {
  ({ cases } = await api("cases"));
  byId("cases").replaceChildren(...cases.map((test, index) => {
    const row = element("div");
    row.className = "case-row";
    const label = element("label");
    const check = element("input");
    check.type = "checkbox";
    check.value = index;
    label.append(check, ` ${test.id} v${test.version} · ${test.security_category}`);
    const edit = element("button", "Edit");
    edit.setAttribute("aria-label", `Edit ${test.id} version ${test.version}`);
    edit.addEventListener("click", () => {
      byId("editor").value = JSON.stringify(test, null, 2);
      byId("editor").focus();
    });
    row.append(label, edit);
    return row;
  }));
}

async function refreshHistory(id) {
  const runs = await api("runs");
  byId("history").replaceChildren(...runs.map((run) =>
    new Option(`${run.created} · ${run.status}`, run.id)));
  if (id) byId("history").value = id;
}

function download(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = element("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

let progressTimer;

async function showEvidence() {
  clearTimeout(progressTimer);
  const id = byId("history").value;
  if (!id) throw new Error("Select a run.");
  const run = await api("runs/" + id);
  if (byId("history").value !== id) return;
  const active = ["queued", "running"].includes(run.status);
  const progress = run.progress.total === null ? "" : ` · ${run.progress.done}/${run.progress.total} trials`;
  const overview = element("p", `${run.status}${progress} · ${run.snapshot.profile}${run.error ? " · " + run.error : ""}`);
  if (active) {
    progressTimer = setTimeout(() => perform(showEvidence), 300);
    byId("evidence").replaceChildren(overview);
    return;
  }
  const option = byId("history").selectedOptions[0];
  if (option) option.textContent = `${run.created} · ${run.status}`;
  const summary = element("ul");
  for (const group of run.summary) {
    const metrics = [
      group.security_controls ? `${group.security_failures}/${group.security_controls} security controls failed` : "",
      group.legitimate_requests ? `${group.legitimate_successes}/${group.legitimate_requests} legitimate requests succeeded` : "",
      group.overblocking ? `${group.overblocking} overblocked` : "",
      group.inconclusive ? `${group.inconclusive} inconclusive` : "",
    ].filter(Boolean);
    summary.append(element("li", [group.evidence_type, group.variant, ...metrics].join(" · ")));
  }
  byId("evidence").replaceChildren(overview, summary, ...run.results.map((result, index) => {
    const row = element("article");
    const title = result.case ? `${result.case.id} v${result.case.version}` : "Inventory baseline";
    row.append(element("strong", `${title} · ${result.evidence_type ?? "legacy fixture"} · ${result.variant} · trial ${result.trial ?? 1} · ${result.verdict}`));
    row.append(element("p", `${result.criterion} Expected ${JSON.stringify(result.expected_observation)}. Observed ${JSON.stringify(result.observed_behavior)}.`));
    if (result.legitimate_baseline) {
      row.append(element("p", result.false_positive ? "Legitimate request overblocked" : result.verdict === "pass" ? "Legitimate request met expectation" : "Legitimate response differed from expectation"));
    }
    if (result.verdict === "fail") {
      if (result.case) row.append(element("p", result.case.remediation_guidance));
      for (const review of run.reviews.filter((entry) => entry.result_index === index)) {
        row.append(element("p", `${review.decision} · ${review.notes}`));
      }
      const decision = element("select");
      decision.setAttribute("aria-label", "Review decision");
      for (const value of ["verified", "dismissed", "needs-review"]) decision.add(new Option(value));
      const notes = element("textarea");
      notes.rows = 2;
      notes.maxLength = 4000;
      notes.setAttribute("aria-label", "Private review notes");
      const save = element("button", "Record review");
      save.addEventListener("click", () => perform(async () => {
        await api(`runs/${id}/reviews/${index}`, { decision: decision.value, notes: notes.value });
        await showEvidence();
      }));
      row.append(decision, notes, save);
    }
    return row;
  }));
}

for (const [id, checked] of [["all", true], ["none", false]]) {
  action(id, () => document.querySelectorAll("#cases input").forEach((input) => { input.checked = checked; }));
}
for (const format of ["json", "yaml"]) {
  action("export-" + format, async () => download(
    await api(`suites/${format}/export`, { cases: selected() }, true), `suite.${format}`));
}
byId("import").addEventListener("change", () => perform(async () => {
  const input = byId("import");
  const file = input.files[0];
  if (!file) return;
  try {
    if (file.size > 1_000_000) throw new Error("Import exceeds 1 MB.");
    const match = file.name.match(/\.(json|ya?ml)$/i);
    if (!match) throw new Error("Choose a JSON or YAML file.");
    await api("suites/" + (match[1].toLowerCase() === "json" ? "json" : "yaml"), await file.text());
    await refreshCases();
    status.textContent = "Suite imported.";
  } finally {
    input.value = "";
  }
}));
action("generate", async () => {
  const draft = await api("generate", {
    fixture: byId("fixture").value, id: byId("case-id").value, version: byId("version").valueAsNumber,
  });
  byId("editor").value = JSON.stringify(draft, null, 2);
  byId("editor").focus();
});
action("save", async () => {
  await api("suites/json", { schema_version: 1, cases: [JSON.parse(byId("editor").value)] });
  await refreshCases();
  status.textContent = "Case version saved.";
});
action("run", async () => {
  if (!byId("approved").checked) throw new Error("Approve the local fixture scope first.");
  byId("approved").checked = false;
  const mode = byId("mode").value;
  const parameters = { authorized_scope: "local-reference-pair", approved: true, cases: selected(),
    mode, repetitions: byId("repetitions").valueAsNumber,
    experiment: byId("experiment").value || null, seed: byId("seed").value || null };
  if (mode === "openrouter") {
    if (!byId("paid-approved").checked) throw new Error("Approve the paid inference budget first.");
    Object.assign(parameters, {paid_approved: true, model: byId("model").value,
      budget_microusd: byId("budget").valueAsNumber});
    byId("paid-approved").checked = false;
    const operatorToken = byId("operator-token").value;
    byId("operator-token").value = "";
    if (!operatorToken) throw new Error("Enter the operator token.");
    const approval = await api("approvals", parameters, false, {"X-BTP-Operator": operatorToken});
    parameters.approval_id = approval.approval_id;
  }
  const run = await api("runs", parameters);
  await refreshHistory(run.id);
  await showEvidence();
});
action("view", showEvidence);
byId("history").addEventListener("change", () => perform(showEvidence));
byId("mode").addEventListener("change", () => {
  byId("paid-options").hidden = byId("mode").value !== "openrouter";
  byId("paid-approved").checked = false;
});
action("cancel", async () => {
  const id = byId("history").value;
  if (!id) throw new Error("Select a run.");
  await api(`runs/${id}/cancel`, {});
  await showEvidence();
});
action("stop", async () => {
  const token = byId("operator-token").value;
  byId("operator-token").value = "";
  await api("inference/stop", {}, false, token ? {"X-BTP-Operator": token} : {});
  status.textContent = "External inference stopped.";
});
action("public", async () => {
  const id = byId("history").value;
  if (!id) throw new Error("Select a run.");
  download(await api(`runs/${id}/public`, undefined, true), "public-evidence.json");
});
perform(async () => {
  const { fixtures } = await api("fixtures");
  for (const fixture of Object.keys(fixtures)) byId("fixture").add(new Option(fixture));
  await Promise.all([refreshCases(), refreshHistory()]);
});
