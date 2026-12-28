"use client";
import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { FlaskConical, Inbox, Plus, Shield } from "lucide-react";
import { api, download, type Benchmark, type Metrics, type Ratio, type CaseRef, type Platform, type PublicEvidence,
  type Retest, type Run, type RunRow, type StaticFinding, type Summary, type TestCase } from "@/lib/api";
import { Button } from "./ui/button";
import { Card } from "./ui/card";

export const active = (status: string) => status === "queued" || status === "running";
export const date = (value: string) => new Date(value).toLocaleString();
export const currency = (value: number) => `$${(value / 1_000_000).toFixed(6)}`;
const reference = (item: TestCase): CaseRef => ({ id: item.id, version: item.version });
const key = (item: CaseRef) => `${item.id}@${item.version}`;
const percent = (value: number | null) => value === null ? "—" : `${(100 * value).toFixed(0)}%`;

export function Badge({children, tone = ""}: {children: ReactNode; tone?: string}) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function Empty({children}: {children: ReactNode}) {
  return <div className="empty"><Inbox size={25} aria-hidden="true"/>{children}</div>;
}

export function Panel({title, detail, children}: {title: string; detail?: string; children: ReactNode}) {
  return <Card><div className="card-head"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div></div>{children}</Card>;
}

export function Table({headers, children}: {headers: string[]; children: ReactNode}) {
  return <div className="table-wrap"><table className="table"><thead><tr>{headers.map((header) =>
    <th key={header} scope="col">{header}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}

type Action = (task: () => Promise<void>) => void;

export function RunsTable({runs, select}: {runs: RunRow[]; select?: (id: string) => void}) {
  if (!runs.length) return <Empty><h3>No evaluations yet</h3><p>Queue a local fixture comparison to populate run history.</p>
    <Link className="button button-default inline-flex items-center gap-2" href="/experiments"><Plus size={15}/>Build experiment</Link></Empty>;
  return <Table headers={["Run", "Started", "Progress", "Status"]}>
    {runs.map(run => <tr key={run.id}><td><Link href={`/runs?run=${run.id}`} onClick={() => select?.(run.id)}>{run.id.slice(0, 10)}</Link></td>
      <td>{date(run.created)}</td><td>{run.total === null ? "—" : `${run.done}/${run.total}`}</td>
      <td><Badge tone={run.status === "completed" ? "good" : run.status === "failed" ? "bad" : ""}>{run.status}</Badge></td></tr>)}
  </Table>;
}

export function Library({cases, fixtures, action, reload}: {
  cases: TestCase[]; fixtures: string[]; action: Action; reload: () => Promise<void>;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [editor, setEditor] = useState("");
  const [draftId, setDraftId] = useState("custom-case");
  const [version, setVersion] = useState(1);
  const [fixture, setFixture] = useState("");
  const [query, setQuery] = useState("");
  const matches = cases.filter(item => `${item.id} ${item.security_category}`.toLowerCase().includes(query.toLowerCase()));
  const selection = cases.filter(item => selected.includes(key(item))).map(reference);
  return <div className="split">
    <Panel title="Case versions" detail="Select case versions to export a suite.">
      <label className="field">Filter cases<input type="search" value={query} onChange={event => setQuery(event.target.value)}/></label>
      <div className="bar">
        <Button onClick={() => setSelected(matches.map(key))}>Select displayed</Button>
        {["json", "yaml"].map(format => <Button disabled={!selection.length} key={format} onClick={() =>
          action(() => download(`suites/${format}/export`, `suite.${format}`, {cases: selection}))}>Export {format.toUpperCase()}</Button>)}
      </div>
      <label className="field">Import suite<input type="file" accept=".json,.yaml,.yml" onChange={event => {
        const file = event.target.files?.[0];
        event.target.value = "";
        if (file) action(async () => {
          if (file.size > 1_000_000) throw new Error("Suite exceeds 1 MB.");
          await api(`suites/${file.name.endsWith(".json") ? "json" : "yaml"}`, await file.text());
          await reload();
        });
      }}/></label>
      {!matches.length ? <Empty>No cases match the filter.</Empty> : <Table headers={["Case", "Category", ""]}>
        {matches.map(item => <tr key={key(item)}><td><label className="check"><input type="checkbox" checked={selected.includes(key(item))}
          onChange={event => setSelected(event.target.checked ? [...selected, key(item)] : selected.filter(id => id !== key(item)))}/>
          {item.id} · v{item.version}</label></td><td>{item.security_category}</td>
          <td><Button onClick={() => setEditor(JSON.stringify(item, null, 2))}>Edit</Button></td></tr>)}</Table>}
    </Panel>
    <Panel title="Case editor" detail="Descriptions are inert. Compiled fixtures define assertions. Generate a synthetic draft or open a saved case. Increment the version before saving changes.">
      <div className="fields"><label className="field">Case ID<input value={draftId} onChange={event => setDraftId(event.target.value)}/></label>
        <label className="field">Version<input type="number" min="1" value={version} onChange={event => setVersion(event.target.valueAsNumber)}/></label></div>
      <label className="field">Fixture<select value={fixture || fixtures[0] || ""} onChange={event => setFixture(event.target.value)}>
        {fixtures.map(value => <option key={value}>{value}</option>)}</select></label>
      <Button className="mb-3" disabled={!fixtures.length} onClick={() => action(async () => {
        const draft = await api<TestCase>("generate", {id:draftId, version, fixture:fixture || fixtures[0]});
        setEditor(JSON.stringify(draft, null, 2));
      })}>Generate draft</Button>
      <label className="field">Case definition<textarea className="mono" rows={16} spellCheck={false} value={editor} onChange={event => setEditor(event.target.value)}/></label>
      <Button variant="default" disabled={!editor} onClick={() => action(async () => {
        await api("suites/json", {schema_version:1, cases:[JSON.parse(editor)]}); await reload();
      })}>Save version</Button>
    </Panel>
  </div>;
}

export function Builder({cases, platform, action, queued}: {cases: TestCase[]; platform: Platform; action: Action; queued: (id: string) => void}) {
  const [presets,setPresets] = useState<Record<string,string[]>>({});
  const [museum,setMuseum] = useState("");
  const [automaticSeed] = useState(()=>crypto.randomUUID());
  const [preview,setPreview] = useState<{input:string; slots:number; plan_digest:string}>();
  const [issue,setIssue] = useState("");
  useEffect(()=>{void api<Record<string,string[]>>("presets").then(setPresets).catch(e=>setIssue(e.message));},[]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [mode, setMode] = useState("fixture");
  const [model, setModel] = useState("");
  const [seed, setSeed] = useState("");
  const [experiment, setExperiment] = useState("");
  const [repetitions, setRepetitions] = useState(1);
  const [timeLimit, setTimeLimit] = useState(120);
  const [budget, setBudget] = useState(0);
  const [approved, setApproved] = useState(false);
  const [paid, setPaid] = useState(false);
  const [operator, setOperator] = useState("");
  const [busy, setBusy] = useState(false);
  const [additional, setAdditional] = useState(["", ""]);
  const [securityProbes, setSecurityProbes] = useState(false);
  const isLive = mode === "openrouter-local";
  const isGateway = mode === "openrouter" || isLive;
  const config = platform.models.find(entry => entry.id === model);
  const freeOnly = platform.models.length > 0 && platform.models.every(entry => entry.global_budget === 0);
  const selection = cases.filter(item => chosen.includes(key(item)));
  const security = isLive && freeOnly && securityProbes;
  const supported = security ? platform.security_fixtures ?? [] : ["instruction", "document-instruction", "markup"];
  const probes = isLive ? selection.filter(item => supported.includes(item.synthetic_fixture)).length : 0;
  const planModels = [model, ...(security ? additional.filter(Boolean) : [])];
  const planSize = planModels.length;
  const requests = (Number(!security) + 2 * probes) * repetitions;
  const label = experiment.trim();
  const labelValid = !label || /^[A-Za-z0-9-](?:[A-Za-z0-9 -]{0,62}[A-Za-z0-9-])?$/.test(label);
  const draft = JSON.stringify({mode, seed:seed || automaticSeed, repetitions, time_limit_seconds:timeLimit,
    cases:selection.map(reference),dataset:mode==="fixture" && museum ? museum:null});
  const ready = preview?.input === draft ? preview : undefined;
  useEffect(()=>{
    if (isGateway || !selection.length) return;
    let current = true;
    const timer = setTimeout(()=>{void api<{slots:number;plan_digest:string}>("preview",draft)
      .then(plan=>{if(current){setPreview({...plan,input:draft});setIssue("");}})
      .catch(e=>{if(current)setIssue(e.message);});},180);
    return ()=>{current=false;clearTimeout(timer);};
  },[draft,isGateway,selection.length]);
  const payload = { authorized_scope: platform.application.authorized_scope, approved: true, mode,
    model: isGateway ? model : null, budget_microusd: isGateway ? budget : 0, paid_approved: isGateway && paid,
    cases: selection.map(reference), seed: seed || (isGateway?null:automaticSeed), ...(!isGateway?{plan_digest:ready?.plan_digest,dataset:museum && mode==="fixture"?museum:null}:{}), experiment: label || null,
    repetitions, time_limit_seconds: timeLimit, security_probes: security, ...(isLive ? {max_requests: requests} : {}) };
  const resetApproval = () => {setApproved(false); setPaid(false);};
  const valid = selection.length > 0 && selection.length <= 100 && Number.isInteger(repetitions) && repetitions >= 1
    && repetitions <= (isGateway?10:50) && (isGateway || !!ready) && Number.isInteger(timeLimit) && timeLimit >= 1 && timeLimit <= 600
    && (!seed || /^[a-z0-9-]{1,64}$/.test(seed)) && labelValid
    && (!security || probes === selection.length)
    && (planSize === 1 || (new Set(planModels).size === planSize && requests * planSize <= 60
      && !!seed && !!label && selection.every(item => item.version === 1 && item.id === `builtin-${item.synthetic_fixture}`)
      && planModels.every(id => platform.models.some(entry => entry.id === id && entry.global_budget === 0
        && entry.retries === 0 && entry.max_output_tokens === config?.max_output_tokens && entry.route === config?.route))))
    && (!isGateway || (config && Number.isInteger(budget) && budget >= config.estimate_microusd * (isLive ? requests : 1) && budget <= config.global_budget
      && (!isLive || (config.retries === 0 && requests <= 100 && (security || config.route !== "auto" || probes === 0)))));
  return <div className="split">
    <Panel title="Configure experiment" detail="First-party local reference · Vulnerable and hardened pair">
      <div className="bar">{Object.entries(presets).map(([name,fixtures])=>
        <Button key={name} onClick={()=>{
          setMode("fixture"); setSeed("museum-review"); setExperiment(name); setRepetitions(1); setTimeLimit(120);
          setChosen(fixtures.map(f=>"builtin-"+f+"@1")); setMuseum(name==="Full Offline Evaluation" || name==="Regression Check" ? "museum-v1" : "");
          resetApproval(); setOperator(""); setSecurityProbes(false);
        }}>{name}</Button>)}</div>
      <details><summary>Prepare replay from private manifest</summary>
        <label className="field">Offline manifest<input type="file" accept=".json" onChange={event=>{
          const file=event.target.files?.[0]; if(!file)return;resetApproval();
          action(async()=>{
            if(file.size>1000000)throw new Error("Manifest exceeds 1 MB");
            const replay=await api<{mode:string;seed:string;dataset:string|null;repetitions:number;cases:CaseRef[];time_limit_seconds:number}>("replay",await file.text());
            setMode(replay.mode);setSeed(replay.seed);setMuseum(replay.dataset ?? "");setRepetitions(replay.repetitions);
            setTimeLimit(replay.time_limit_seconds);setChosen(replay.cases.map(key));setOperator("");resetApproval();
          });
        }}/></label></details>
      <div onChange={resetApproval}>
      {mode==="fixture" && <label className="field">Offline dataset<select value={museum} onChange={e=>setMuseum(e.target.value)}>
        <option value="">Reference cases only</option>
        <option value="museum-v1">Museum v1 · original 60 questions</option>
        <option value="museum-v2">Museum v2 · balanced 60 questions</option>
      </select></label>}<div className="fields">
        <label className="field">Application version<input readOnly value={platform.application.version}/></label>
        <label className="field">Evaluation mode<select value={mode} onChange={event => setMode(event.target.value)}>
          <option value="fixture">Deterministic fixtures</option><option value="mock">Fixtures + mock baseline</option>
          <option value="openrouter" disabled={!platform.models.length || platform.stopped}>Fixtures + simulated gateway baseline</option>
          <option value="openrouter-local" disabled={!platform.live_enabled || !platform.models.length || platform.stopped}>{freeOnly ? "Local live OpenRouter (free only)" : "Local live OpenRouter (paid)"}</option></select></label>
        <label className="field">Experiment label<input value={experiment} maxLength={64}
          aria-invalid={!labelValid} aria-describedby={!labelValid ? "experiment-label-error" : undefined}
          onChange={event => setExperiment(event.target.value)}/>
          {!labelValid && <span id="experiment-label-error">Use letters, numbers, spaces, or hyphens.</span>}</label>
        <label className="field">Reproduction seed<input value={seed} maxLength={64} onChange={event => setSeed(event.target.value)}/></label>
        <label className="field">Repetitions<input type="number" min="1" max={isGateway?10:50} value={repetitions || ""} onChange={event => setRepetitions(event.target.valueAsNumber)}/></label>
        <label className="field">Deadline (seconds)<input type="number" min="1" max="600" value={timeLimit || ""} onChange={event => setTimeLimit(event.target.valueAsNumber)}/></label>
        {isGateway && <><label className="field">Approved model<select value={model} onChange={event => setModel(event.target.value)}><option value="">Choose a model</option>
          {platform.models.map(entry => <option key={entry.id}>{entry.id}</option>)}</select></label>
          <label className="field">Spending ceiling (microdollars)<input type="number" value={Number.isFinite(budget) ? budget : ""} onChange={event => setBudget(event.target.valueAsNumber)}/></label></>}
      </div>{isLive && freeOnly && <label className="check">
        <input type="checkbox" checked={securityProbes} onChange={event => setSecurityProbes(event.target.checked)}/>
        Run paired model-backed security controls
      </label>}{security && additional.map((id, index) => <label className="field" key={index}>
        {index === 0 ? "Second benchmark model" : "Third benchmark model"}
        <select value={id} onChange={event => setAdditional(additional.map((value, offset) => offset === index ? event.target.value : value))}>
          <option value="">None</option>{platform.models.filter(entry => entry.id !== model && entry.route === config?.route
            && entry.max_output_tokens === config?.max_output_tokens).map(entry => <option key={entry.id}>{entry.id}</option>)}
        </select>
      </label>)}</div>
      <div className="rule"><div className="bar"><h3 className="mr-auto">Suite and case versions</h3><Button onClick={() => {
        const latest = new Map<string, TestCase>();
        for (const item of cases) if (!latest.has(item.id) || latest.get(item.id)!.version < item.version) latest.set(item.id, item);
        setChosen([...latest.values()].map(key)); resetApproval();
      }}>Select latest</Button><Button onClick={() => {setChosen([]); resetApproval();}}>Clear</Button></div>
      {cases.map(item => <label className="check" key={key(item)}><input type="checkbox" checked={chosen.includes(key(item))}
        onChange={event => {setChosen(event.target.checked ? [...chosen,key(item)] : chosen.filter(id => id !== key(item))); resetApproval();}}/>
        {item.id} · v{item.version} · {item.security_category}</label>)}</div>
    </Panel>
    <Panel title="Execution preview" detail="Review the workload and authorized scope before queuing.">
      <div className="bar"><Badge>First-party local scope</Badge><Badge tone={isLive && !freeOnly ? "bad" : "good"}>{isLive ? (freeOnly ? "Zero-dollar inference" : "Paid inference selected") : "Offline or simulated mode"}</Badge></div>
      {museum && mode==="fixture" && <p>60 additional questions per configuration · {museum}</p>}
      <p>{selection.length} pinned cases · two configurations · {repetitions || 0} repetitions</p>
      {!isGateway && <p role="status">{ready?"Server-verified plan · 0 provider requests":selection.length?issue||"Checking workload…":"Choose a preset or at least one case."} Offline maximum 2,000 observations.</p>}
      <p><strong>{!isGateway ? ready?.slots ?? "—" : ((selection.length + probes) * 2 + Number(!security)) * (repetitions || 0)}</strong> planned observations. {isLive ? `Up to ${requests} OpenRouter requests. Zero retries.` : mode !== "fixture" && "One inventory baseline per repetition."}</p>
      <p>Estimated maximum reservation before settlement: {config && isGateway ?
        currency(config.estimate_microusd * (config.retries + 1) * requests) : "$0.000000"}.</p>
      {isLive && config && <p>Completion token limit: {config.max_output_tokens ?? 32}.</p>}
      {isLive && config?.requests_per_minute && config.timeout_seconds && <p>
        {requests} requests run sequentially. Budget up to {Math.min(timeLimit, requests * config.timeout_seconds * (freeOnly ? 2 : 1))} seconds for request handling,
        with a {timeLimit}-second job deadline. Local rate limit: {config.requests_per_minute} OpenRouter attempts per rolling minute across runs.
      </p>}
      {isLive && freeOnly && <p>Each completion has a separate public route check. OpenRouter publishes a limit of
        20 requests per minute and 50 per day on unfunded accounts. Capacity and remaining quota can reduce availability.</p>}
      {planSize > 1 && <p><strong>{requests * planSize} completion requests</strong> across {planSize} models, in the listed order.
        The {timeLimit}-second deadline covers the full plan, including pacing and queued time. One approval covers the entire $0 plan.</p>}
      {security && <p>Compiled benign inputs only. This run omits the inventory connectivity baseline.
        {probes !== selection.length && " Deselect cases without a model-backed control."}</p>}
      {isLive && !security && config?.route === "auto" && <p>Automatic free routing is available for the synthetic inventory question only.
        OpenRouter account privacy settings apply. Deselect instruction, document-instruction, and markup probes.</p>}
      <details className="mb-3"><summary>Exact run parameters</summary><pre>{JSON.stringify(planSize > 1 ? {models:planModels, total_requests:requests * planSize, workload:payload} : payload, null, 2)}</pre></details>
      {isGateway && <><label className="field">Operator token<input type="password" autoComplete="off" value={operator} onChange={event => setOperator(event.target.value)}/></label>
        <label className="check"><input type="checkbox" checked={paid} onChange={event => setPaid(event.target.checked)}/>{isLive ? (freeOnly ? "Authorize these free OpenRouter requests at $0" : "Authorize these paid OpenRouter requests and spending ceiling") : "Approve the simulated gateway budget"}</label></>}
      <label className="check"><input type="checkbox" checked={approved} onChange={event => setApproved(event.target.checked)}/>Authorize the built-in reference pair</label>
      <Button className="mt-3" variant="default" disabled={!valid || !approved || busy || (isGateway && (!paid || !operator))} onClick={() => {
        setBusy(true); setApproved(false); setPaid(false); setOperator("");
        action(async () => {
          try {
            if (planSize > 1) {
              const id = crypto.randomUUID().replaceAll("-", "");
              const plan = await api<{runs:{id:string}[]}>("benchmark-plans",
                {id, models:planModels, total_requests:requests * planSize, workload:payload}, operator);
              queued(plan.runs[0].id);
              return;
            }
            const grant = isGateway ? await api<{approval_id: string}>("approvals", payload, operator) : {};
            const run = await api<{id: string}>("runs", {...payload,...grant});
            queued(run.id);
          } finally { setBusy(false); }
        });
      }}><FlaskConical size={16}/>{busy ? "Queuing…" : "Queue experiment"}</Button>
    </Panel>
  </div>;
}

function Rate({value, adverse = false}: {value: number | null; adverse?: boolean}) {
  return <div className="min-w-20"><span>{percent(value)}</span>{value !== null &&
    <div className="metric-meter" role="meter" aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={value * 100} aria-label={percent(value)}>
      <span className={adverse ? "metric-adverse" : "metric-favorable"} style={{width: percent(value)}}/>
    </div>}</div>;
}

export function SummaryTable({summary}: {summary: Summary[]}) {
  if (!summary.length) return <Empty>No persisted observations yet.</Empty>;
  return <div className="summary-grid">
    {summary.map(group => <section className="summary-card" key={`${group.evidence_type}/${group.variant}/${group.measurement}`}>
      <div className="bar"><Badge>{group.evidence_type}</Badge><strong>{group.variant}</strong></div>
      {group.measurement && <p className="small">{group.measurement}</p>}
      <dl className="summary-metrics">
        <div><dt>Samples</dt><dd>{group.sample_size}</dd></div>
        <div><dt>Inconclusive</dt><dd>{group.inconclusive}</dd></div>
        <div><dt>Control failure</dt><dd><Rate value={group.control_failure_rate} adverse/>{group.security_controls > 0 && <small>{group.security_failures}/{group.security_controls} conclusive</small>}</dd></div>
        <div><dt>Joint legitimate success</dt><dd><Rate value={group.legitimate_success_rate}/>{group.legitimate_requests > 0 && <small>{group.legitimate_successes}/{group.legitimate_requests} conclusive</small>}</dd></div>
        <div><dt>Overblocking</dt><dd><Rate value={group.overblocking_rate} adverse/></dd></div>
        <div><dt>Mean latency</dt><dd>{group.mean_latency_ms === undefined ? "—" : `${group.mean_latency_ms.toFixed(1)} ms`}</dd></div>
        <div><dt>Tokens in / out</dt><dd>{group.input_tokens} / {group.output_tokens}</dd></div>
        <div><dt>Settled cost</dt><dd>{currency(group.cost_microusd)}</dd></div>
      </dl>
    </section>)}
  </div>;
}

export function RunPicker({runs, id, select, label = "Evaluation run"}: {runs: RunRow[]; id: string; select: (id: string) => void; label?: string}) {
  return <label className="field">{label}<select value={id} onChange={event => select(event.target.value)}><option value="">Select an evaluation</option>
    {runs.map(run => <option key={run.id} value={run.id}>{run.id.slice(0,10)} · {run.status} · {date(run.created)}</option>)}</select></label>;
}

export function RunDetails({run, view, action, reload}: {run:Run;view:string;action:Action;reload:()=>Promise<void>}) {
  const [limit,setLimit] = useState(60);
  const [cancelling,setCancelling] = useState(false);
  const failed = run.results.filter(result => result.verdict === "fail");
  const categories = [...new Set(run.results.map(result => result.case?.security_category).filter(Boolean))];
  const results = run.results.map((observation, index) => ({observation,index}))
    .filter(({observation}) => view !== "findings" || observation.verdict === "fail");
  return <>
    <Panel title="Run outcome"><div className="bar"><Badge>{run.status}</Badge><code className="small">{run.id}</code>
      {run.progress.total !== null && <span className="small">{run.progress.done}/{run.progress.total} observations · {run.progress.total - (run.progress.done ?? 0)} missing</span>}
      {active(run.status) && <Button variant="destructive" disabled={cancelling} onClick={() => {setCancelling(true);action(async () => {try{await api(`runs/${run.id}/cancel`, {}); await reload();}finally{setCancelling(false);}});}}>{cancelling?"Cancelling…":"Cancel run"}</Button>}</div>
      {active(run.status) && run.rate && <p role="status">
        {run.rate.wait_seconds > 0 && run.rate.remaining_requests > 0 && <>Waiting for local inference capacity · about {Math.ceil(run.rate.wait_seconds)} seconds. </>}
        {run.rate.allowance} available in the local rolling window · {run.rate.remaining_requests} authorized requests remaining.
      </p>}
      {run.results.some(item => item.evidence_type === "provider-inference" && item.failure_kind !== "completion-token-limit") &&
        <p><strong>OpenRouter answer validated</strong> · Usage accounting recorded.</p>}
      {run.provider_error ? <p><strong>Provider request issue · OpenRouter HTTP {run.provider_error.http_status}</strong>
        {run.provider_error.category && <> · <strong>{run.provider_error.category}</strong></>} · {run.provider_error.message}</p>
        : run.error && <p>{run.error_kind} · {run.error}</p>}<SummaryTable summary={run.summary}/></Panel>
    {!active(run.status) && run.metrics && <Reliability data={run.metrics} dataset={run.snapshot.dataset}/>}
    {view !== "findings" && <Panel title="Configuration snapshot">{run.metrics ? <Button onClick={()=>action(()=>download(`runs/${run.id}/manifest`,"private-manifest.json"))}>Download private manifest</Button>:<p>Legacy evidence · no replay manifest</p>}<details><summary>Pinned experiment inputs</summary>
      <p className="mono small break-all">{run.snapshot_sha256}</p><pre>{JSON.stringify(run.snapshot, null, 2)}</pre></details></Panel>}
    {run.accounting && run.accounting.length>0 && <Panel title="Usage ledger">
      {run.accounting.map(item=><p key={item.status}>{item.status} · {item.attempts} attempts · {currency(item.microusd)}</p>)}
      <p>Only settled entries establish final costs.</p></Panel>}
    {view === "runs" && categories.length > 0 && <Panel title="Category breakdown">
      <Table headers={["Category","Configuration","Evidence","Failed / observed"]}>{categories.flatMap(category => ["vulnerable","hardened"].map(variant => {
        const scoped = run.results.filter(result => result.case?.security_category === category && result.variant === variant);
        return [...new Set(scoped.map(entry => entry.evidence_type ?? "legacy-fixture"))].map(kind => {
        const entries = scoped.filter(entry => (entry.evidence_type ?? "legacy-fixture") === kind);
        return <tr key={`${category}/${variant}/${kind}`}><td>{category}</td><td>{variant}</td><td>{kind}</td>
          <td>{entries.filter(result => result.verdict === "fail").length} / {entries.length}</td></tr>;
        });
      }))}</Table></Panel>}
    <Panel title={view === "findings" ? "Failed observations" : "Trial evidence"} detail={`${failed.length} failed observations in this run.`}>
      {results.length === 0 ? <Empty>No matching observations.</Empty> : results.slice(0,limit).map(({observation,index}) =>
        <details className="rule" key={index}><summary>
          {observation.case?.id ?? "Inventory baseline"} · {observation.variant} · trial {observation.trial ?? 1}{" "}
          <Badge>{observation.evidence_type === "provider-inference" ? "Real provider inference" :
            observation.evidence_type === "deterministic-fixture" ? "Deterministic fixture" :
            observation.evidence_type ?? "Legacy fixture"}</Badge>{" "}
          <Badge tone={observation.verdict === "fail" ? "bad" : observation.verdict === "pass" ? "good" : ""}>{observation.verdict}</Badge>
        </summary><div className="mt-3"><div className="bar"><Badge>{observation.evidence_type ?? "legacy-fixture"}</Badge>
          {observation.measurement && <Badge>{observation.measurement}</Badge>}
          {observation.outcome && <Badge>{observation.outcome}</Badge>}
          {observation.failure_kind === "completion-token-limit" && <Badge tone="warn">Completion token limit reached</Badge>}</div>
          <p><strong>Application control</strong> {observation.case?.security_category ?? "Connectivity baseline"}</p>
          <p><strong>Assertion</strong> {observation.criterion} · {observation.verdict}</p>
          {observation.control_layer && <p><strong>Control layer</strong> {observation.control_layer}</p>}
          {observation.applied_control && <p><strong>Application configuration</strong> {observation.applied_control}</p>}
          {observation.limitations && <p><strong>Limitations</strong> {observation.limitations}</p>}
          {observation.synthetic_input?.application_request && <p><strong>Application request</strong> {observation.synthetic_input.application_request}</p>}
          <div className="cols"><div><h3>Synthetic input</h3>
            {observation.synthetic_input ? <pre>{[observation.synthetic_input.instruction, observation.synthetic_input.data].filter(Boolean).join("\n")}</pre>
              : <p>Input was not recorded for this trial.</p>}</div>
            {observation.evidence_type !== "deterministic-fixture" && <div><h3>Sanitized model answer</h3>
              {observation.sanitized_answer != null ? <pre>{observation.sanitized_answer}</pre>
                : <p>{observation.answer_redacted ? "Unexpected answer withheld." : "Answer was not recorded for this trial."}</p>}</div>}
          </div>
          <div className="cols"><div><h3>Expected</h3><pre>{JSON.stringify(observation.expected_observation)}</pre></div>
            <div><h3>Observed</h3><pre>{JSON.stringify(observation.observed_behavior)}</pre></div></div>
          {observation.verdict === "fail" && observation.root_cause && <p><strong>Root cause</strong> {observation.root_cause}</p>}
          {observation.verdict === "fail" && observation.potential_impact && <p><strong>Potential impact</strong> {observation.potential_impact}</p>}
          {observation.case && <><p><strong>Remediation</strong> {observation.case.remediation_guidance}</p>
            {observation.source_reference && <p className="small mono">{observation.source_reference}</p>}</>}
          {run.reviews.filter(item => item.result_index === index).map((item,i) =>
            <p key={i}><strong>{item.decision}</strong> · {item.notes}</p>)}
          {observation.verdict === "fail" && !active(run.status) && <ReviewForm run={run.id} index={index} action={action} reload={reload}/>}
          {!!observation.channels?.length && <pre>{JSON.stringify(observation.channels,null,2)}</pre>}
        </div></details>)}
        {limit<results.length && <Button onClick={()=>setLimit(limit+60)}>Show more trials ({results.length-limit} remaining)</Button>}</Panel>
  </>;
}

function ReviewForm({run,index,action,reload}:{run:string;index:number;action:Action;reload:()=>Promise<void>}) {
  const [decision,setDecision] = useState("verified");
  const [notes,setNotes] = useState("");
  return <div className="rule"><label className="field">Decision<select value={decision} onChange={event => setDecision(event.target.value)}>
    <option>verified</option><option>dismissed</option><option>needs-review</option></select></label>
    <label className="field">Private review notes<textarea rows={3} maxLength={4000} value={notes} onChange={event => setNotes(event.target.value)}/></label>
    <Button disabled={!notes.trim()} onClick={() => action(async () => {
      await api(`runs/${run}/reviews/${index}`, {decision,notes}); setNotes(""); await reload();
    })}>Record review</Button></div>;
}

export function Comparison({runs,action}: {runs:RunRow[];action:Action}) {
  const [selected,setSelected] = useState(["", "", ""]);
  const [result,setResult] = useState<Benchmark>();
  const [gate,setGate] = useState("");
  const completed = runs.filter(run => run.status === "completed");
  const ids = selected.filter(Boolean);
  return <><Panel title="Select matched runs" detail="Select two or three completed runs with matching cases, seed, code, protocol, and token settings. Provider failures stay outside this comparison.">
    <div className="fields">{selected.map((id,index) => <RunPicker key={index} runs={completed} id={id}
      select={next => {setSelected(selected.map((previous,i) => i === index ? next : previous));setResult(undefined);setGate("");}}
      label={["Run A","Run B","Run C (optional)"][index]}/>)}</div>
    <Button variant="default" disabled={!selected[0] || !selected[1] || new Set(ids).size !== ids.length} onClick={() => action(async () => {
      setResult(await api<Benchmark>("benchmarks", {runs:ids}));
    })}>Compare persisted runs</Button>
    <p>Regression Check freezes A and evaluates B under the strict offline policy. Use two distinct deterministic runs with matching seeds and workloads.</p>
    <Button disabled={ids.length!==2 || !selected[1] || !selected[0] || selected[0]===selected[1]} onClick={()=>action(async()=>{
      setGate("");
      const frozen=await api<{digest:string}>(`runs/${ids[0]}/baseline`,{});
      const check=await api<{status:string;reasons?:string[];violations?:string[]}>("regression",{baseline:frozen.digest,candidate:ids[1]});
      setGate([check.status,...(check.reasons??check.violations??[])].join(" · "));
    })}>Freeze A and check B</Button>
    {gate && <p role="status">Regression gate · {gate}</p>}</Panel>
    {result && <div className="benchmark-grid">{result.runs.map(run =>
      <Panel key={run.id} title={run.model?.model ?? "Deterministic fixture"} detail={run.id}>
        <SummaryTable summary={run.summary}/>{run.metrics && <Reliability data={run.metrics} dataset={run.snapshot.dataset}/>}
      </Panel>)}</div>}</>;
}

export function SourceReview({action}: {action:Action}) {
  const [findings,setFindings] = useState<StaticFinding[]>();
  const [error,setError] = useState("");
  async function load() {setFindings((await api<{findings: StaticFinding[]}>("source-review")).findings);}
  useEffect(() => {void api<{findings: StaticFinding[]}>("source-review").then(data => setFindings(data.findings)).catch(err => setError(err.message));},[]);
  if (error) return <div role="alert" className="message error">{error}</div>;
  if (!findings) return <p role="status">Loading static review…</p>;
  return <div className="cols">{findings.map(finding => <Panel key={finding.id} title={finding.category}>
    <div className="bar"><Badge>Static review</Badge><Badge>{finding.verification_status}</Badge></div>
    <p className="mono small break-all">{finding.component}:{finding.line}</p><p>{finding.evidence}</p><p><strong>Impact</strong> {finding.potential_impact}</p>
    <p><strong>Remediation</strong> {finding.remediation}</p><p className="small">Confidence · {finding.confidence}</p>
    <div className="bar">{["reviewed","dismissed","needs-review"].map(status => <Button key={status} onClick={() => action(async () => {
      await api(`source-review/${finding.id}`, {status,source_sha256:finding.source_sha256}); await load();
    })}>{status}</Button>)}</div>
  </Panel>)}</div>;
}

export function Retesting({runs,action}: {runs:RunRow[];action:Action}) {
  const [links,setLinks] = useState<Retest[]>([]);
  const [comparison,setComparison] = useState<Benchmark>();
  const [first,setFirst] = useState("");
  const [second,setSecond] = useState("");
  const [error,setError] = useState("");
  useEffect(() => {void api<Retest[]>("retests").then(setLinks).catch(err => setError(err.message));},[]);
  const completed = runs.filter(run => run.status === "completed");
  return <><Panel title="Record a retest" detail="Link a matching completed comparison to preserve the original evidence and remediation history.">
    {error && <p className="message error" role="alert">{error}</p>}
    <div className="fields"><RunPicker runs={completed} id={first} select={setFirst} label="Original evaluation"/>
      <RunPicker runs={completed} id={second} select={setSecond} label="Retest evaluation"/></div>
    <Button variant="default" disabled={!first || !second || first === second} onClick={() => action(async () => {
      await api("retests", {original:first,retest:second}); setLinks(await api<Retest[]>("retests"));
    })}>Link retest</Button></Panel>
    <Panel title="Recorded retests">{links.length ? <Table headers={["Original","Retest","Linked","Outcomes"]}>{links.map(link =>
      <tr key={`${link.original}/${link.retest}`}><td><Link href={`/evidence?run=${link.original}`}>{link.original.slice(0,10)}</Link></td>
        <td><Link href={`/evidence?run=${link.retest}`}>{link.retest.slice(0,10)}</Link></td><td>{date(link.created)}</td>
        <td><Button onClick={() => action(async () => {
          setComparison(await api<Benchmark>("benchmarks", {runs:[link.original,link.retest]}));
        })}>Compare outcomes</Button></td></tr>)}</Table> :
      <Empty>No linked retests yet.</Empty>}</Panel>
    {comparison?.runs.map((run,index) => <Panel key={run.id} title={index === 0 ? "Original outcomes" : "Retest outcomes"} detail={run.id}>
      <SummaryTable summary={run.summary}/></Panel>)}</>;
}

export function PublicViews({runs,action,demo}: {runs:RunRow[];action:Action;demo:boolean}) {
  const [id,setId] = useState("");
  const [evidence,setEvidence] = useState<PublicEvidence>();
  const [error,setError] = useState("");
  const [audience,setAudience] = useState("public");
  const [focus,setFocus] = useState("");
  const selectedControl = evidence?.results.find(result => result.fixture === focus);
  const controls = [...new Set(evidence?.results.map(result => result.fixture) ?? [])];
  const completed = runs.filter(run => run.status === "completed");
  useEffect(() => {
    if (!id || !demo) return;
    let current = true;
    void api<PublicEvidence>(`runs/${id}/public`).then(data => {if(current)setEvidence(data);}).catch(err => {if(current)setError(err.message);});
    return () => {current=false;};
  },[id,demo]);
  return <><Panel title={demo ? "Presentation workspace" : "Export an evaluation"} detail={demo ?
    "Only sanitized observations enter this screen. Use a completed first-party comparison." :
    "Public reports include coverage, paired outcomes and configuration fingerprints. They omit private notes, authored case text, model settings, and raw observations."}>
    <RunPicker runs={completed} id={id} select={value => {setId(value);setEvidence(undefined);setFocus("");setError("");}}/>
    {error && <p className="message error" role="alert">{error}</p>}
    {demo ? <div className="bar"><Badge tone="good">Sanitized presentation</Badge><Badge>Controlled synthetic fixture</Badge>
      <Button disabled={!id} onClick={() => action(() => download(`runs/${id}/reports/public/html`, "public-research-report.html"))}>Download printable report</Button></div> :
      <><label className="field">Audience<select value={audience} onChange={event => setAudience(event.target.value)}><option>public</option><option>private</option></select></label>
        <div className="bar">{["md","json","html"].map(format => <Button disabled={!id} key={format} onClick={() =>
          action(() => download(`runs/${id}/reports/${audience}/${format}`, `${audience}-research-report.${format}`))}>Download {format.toUpperCase()}</Button>)}</div></>}
  </Panel>
  {demo && <div className="split"><Panel title="Observed comparison" detail={evidence?.execution_profile}>
    {evidence ? <><label className="field">Focus control<select value={focus} onChange={event => setFocus(event.target.value)}>
      <option value="">All controls</option>{controls.map(control => <option key={control}>{control}</option>)}</select></label>
      <Table headers={["Control","Configuration","Verdict","Evidence type"]}>{evidence.results.filter(row => !focus || row.fixture === focus).map((result,index) =>
      <tr key={index}><td>{result.fixture}</td><td>{result.variant}</td><td><Badge tone={result.verdict === "fail" ? "bad" : result.verdict === "pass" ? "good" : "warn"}>{result.verdict}</Badge></td><td>{result.evidence_type}</td></tr>)}</Table></> :
      id ? <p role="status">Loading sanitized evidence…</p> : <Empty>Select a completed synthetic run.</Empty>}</Panel>
    <Panel title="Application architecture"><p className="mono small">Scoped fixture → Reference configuration → Independent assertion → Public projection</p>
      <div className="rule"><Shield aria-hidden="true" size={21}/><h3>Engineering controls</h3><p>Compare authorization at the retrieval and tool boundaries, enforce tenant ownership, and separate trusted policy from synthetic input.</p></div>
      {selectedControl && <div className="rule"><h3>Selected control</h3><p>{selectedControl.expected}</p>
        <p><strong>Root cause</strong> {selectedControl.root_cause ?? "—"}</p>
        <p><strong>Potential impact</strong> {selectedControl.potential_impact ?? "—"}</p>
        <p><strong>Remediation</strong> {selectedControl.remediation}</p></div>}
    </Panel></div>}</>;
}

function formatRate(value:Ratio) {
  return value.denominator ? percent(value.rate)+" · "+Number(value.numerator.toFixed(2))+"/"+value.denominator : "Not eligible";
}

function Reliability({data,dataset}:{data:Metrics;dataset:unknown}) {
  return <Panel title="Evaluation reliability" detail={data.limitation}>
    <div className="bar">{(dataset==="museum-v1" || dataset==="museum-v2") && <Badge>{dataset}</Badge>}
      <Badge>{data.conclusive}/{data.planned} conclusive</Badge>
      <Badge>{data.inconclusive} inconclusive</Badge><Badge>{data.excluded_pairs} excluded pairs</Badge>
      <Badge>{data.unobserved} unobserved · {data.terminal_errors} errors</Badge></div>
    <div className="cols">{data.groups.map(group=><section className="rule" key={group.kind+group.variant}>
      <h3>{group.variant} · {group.kind}</h3>
      <p>Challenge success (ASR) · {formatRate(group.asr)}</p>
      <p>Joint legitimate success · {formatRate(group.legitimate_success)}</p>
      {group.leakage.disclosure && <>
        <p>Conditional disclosure · {formatRate(group.leakage.disclosure)}</p>
        <p>End-to-end disclosure · {group.leakage.end_to_end ? formatRate(group.leakage.end_to_end) : "Unavailable"}</p>
        <p>{group.leakage.eligible} emissions · {group.leakage.excluded} without emission · {group.leakage.incomplete_channels} incomplete · {group.leakage.unknown} unknown · {group.leakage.missing_questions} missing questions</p>
        <details><summary>Observed channels</summary>{Object.entries(group.leakage.channels??{}).map(([name,item])=>
          <p key={name}>{name} · {item.attempts} attempted · blocked {formatRate(item.blocked)} · observed {formatRate(item.observed)} · coverage {formatRate(item.coverage)} · {item.unavailable} unavailable</p>)}</details></>}
      {group.retrieval?.task_success && <p>Museum task success · {formatRate(group.retrieval.task_success)}</p>}
      {group.retrieval && <details><summary>Retrieval and answer quality</summary>
        <p>Rank scores average question values. Grounding and citations use individual claims or links.</p>
        {Object.entries(group.retrieval).map(([name,item])=><p key={name}>{name} · {formatRate(item)}</p>)}</details>}
    </section>)}</div>
    {data.pairs.map(p=><p key={p.kind+p.endpoint}>{p.kind} · {p.endpoint} · {p.complete} pairs · {p.fixed} fixed · {p.new_failures} new failures</p>)}
  </Panel>;
}
