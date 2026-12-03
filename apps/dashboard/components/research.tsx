"use client";

import {useEffect, useState, type FormEvent} from "react";
import Link from "next/link";
import {api, download, type RunRow} from "@/lib/api";
import {Badge, Panel, RunPicker} from "./panels";
import {Button} from "./ui/button";

type Application = {
  id: string; name: string; repository_url: string | null; pinned_commit: string | null;
  license: string | null; architecture: string; authorized_scope: string; execution: string;
};
type Finding = {
  id: number; application: string; fixture: string; original: string; retest: string;
  source: {component: string; line: number; potential_impact: string};
  severity_justification: string; limitations: string;
};
type FindingLink = Pick<Finding,"id" | "application" | "fixture">;
type Disclosure = {
  application: string; control: string; evidence_type: string; root_cause: string;
  remediation: string; before: string; after: string; limitations: string;
};
type Action = (callback: () => Promise<void>) => void;
const fields = [
  ["id", "Application ID", 64], ["name", "Application name", 100],
  ["repository_url", "Repository HTTPS URL", 300], ["pinned_commit", "Full commit hash", 64],
  ["license", "License", 100], ["architecture", "Architecture", 1000], ["authorized_scope", "Authorized testing scope", 1000],
] as const;

export function ApplicationRegistry({action}: {action: Action}) {
  const [apps,setApps] = useState<Application[]>([]);
  const [error,setError] = useState("");
  useEffect(() => {void api<Application[]>("applications").then(setApps).catch(err => setError(err.message));},[]);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = Object.fromEntries(new FormData(form));
    action(async () => {
      const app = await api<Application>("applications", payload);
      setApps(previous => [...previous, app]);
      form.reset();
    });
  }
  return <Panel title="Research applications">
    <p><Link href="/assessments/index.html" prefetch={false} className="button button-outline inline-flex">Compare local case studies</Link></p>
    {error && <p role="alert">{error}</p>}
    {apps.map(app => <section className="rule" key={app.id}>
      <div className="bar"><h3>{app.name}</h3><Badge>{app.execution}</Badge></div>
      <p>{app.architecture}</p><p>{app.authorized_scope}</p>
      {(["open-rag-bot", "chatbot-engine", "letta-oss-ui", "librechat", "langflow"].includes(app.id)) &&
        <a className="button button-outline inline-flex" href={`/assessments/${app.id}.html`}>Open sanitized assessment</a>}
      {app.repository_url && <p className="break-all">{app.repository_url} · {app.pinned_commit} · {app.license}</p>}
    </section>)}
    <details className="rule"><summary>Register application metadata</summary>
      <form onSubmit={submit}>
        <p>Record provenance and the declared scope. Registration cannot launch an application.</p>
        <div className="fields">{fields.map(([key,label,max]) =>
          <label className="field" key={key}>{label}{max === 1000
            ? <textarea name={key} required maxLength={max}/>
            : <input name={key} required maxLength={max} type={key === "repository_url" ? "url" : "text"}/>}</label>)}</div>
        <Button type="submit">Save registration</Button>
      </form>
    </details>
  </Panel>;
}

export function ResearchFindings({runs,action,presentation = false}: {runs: RunRow[]; action: Action; presentation?: boolean}) {
  const [findings,setFindings] = useState<Finding[]>([]);
  const [publicFindings,setPublicFindings] = useState<FindingLink[]>([]);
  const [original,setOriginal] = useState("");
  const [retest,setRetest] = useState("");
  const [selected,setSelected] = useState("");
  const [preview,setPreview] = useState<Disclosure>();
  const [error,setError] = useState("");
  useEffect(() => {
    const load = presentation ? api<FindingLink[]>("research-findings/presentation").then(setPublicFindings)
      : api<Finding[]>("research-findings").then(setFindings);
    void load.catch(err => setError(err.message));
  },[presentation]);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = Object.fromEntries(new FormData(form));
    action(async () => {
      const finding = await api<Finding>("research-findings", {...payload,original,retest});
      setFindings(previous => [finding,...previous]);
      form.reset();
    });
  }
  useEffect(() => {
    if (!presentation || !selected) return;
    let current = true;
    void api<Disclosure>(`research-findings/${selected}/disclosure`).then(data => {
      if (current) setPreview(data);
    }).catch(err => {if (current) setError(err.message);});
    return () => {current = false;};
  },[presentation,selected]);
  const completed = runs.filter(run => run.status === "completed");
  return <Panel title={presentation ? "Verified finding presentation" : "Verified research findings"}>
    {error && <p role="alert">{error}</p>}
    {!presentation && <details><summary>Record a finding</summary>
      <form onSubmit={submit}>
        <p>Review the source item, verify a challenged observation, and link a matched deterministic rerun first.</p>
        <label className="field">Reviewed source item<select name="source_id">
          <option value="tenant-policy">Tenant isolation</option><option value="rag-policy">Retrieval boundaries</option>
          <option value="instruction-source">Instruction hierarchy</option><option value="tool-dispatch">Tool permission</option>
          <option value="rendering">Output handling</option>
        </select></label>
        <div className="fields"><RunPicker runs={completed} id={original} select={setOriginal} label="Original run"/>
          <RunPicker runs={completed} id={retest} select={setRetest} label="Matched rerun"/></div>
        <label className="field">Private severity justification<textarea name="severity_justification" required maxLength={1000}/></label>
        <label className="field">Private limitations<textarea name="limitations" required maxLength={1000}/></label>
        <Button type="submit" disabled={!original || !retest || original === retest}>Record verified finding</Button>
      </form>
    </details>}
    {presentation ? <>
      <label className="field">Verified finding<select value={selected} onChange={event => {
        const id = event.target.value;
        setSelected(id); setPreview(undefined); setError("");
      }}><option value="">Select a finding</option>{publicFindings.map(item =>
        <option key={item.id} value={item.id}>{item.application} · {item.fixture}</option>)}</select></label>
      {preview && <section className="rule">
        <div className="bar"><h3>{preview.application}</h3><Badge>{preview.evidence_type}</Badge></div>
        <p>{preview.control}</p><p><strong>Root cause</strong> {preview.root_cause}</p>
        <p><strong>Remediation</strong> {preview.remediation}</p>
        <p><strong>Before</strong> {preview.before}</p><p><strong>After and retest</strong> {preview.after}</p>
        <p>{preview.limitations}</p>
      </section>}
    </> : findings.map(item => <section className="rule" key={item.id}>
      <h3>{item.fixture}</h3><p>{item.source.component}:{item.source.line}</p>
      <p>{item.severity_justification}</p><p>{item.limitations}</p>
      <div className="bar"><Link href={`/evidence?run=${item.original}`}>Original evidence</Link>
        <Link href={`/evidence?run=${item.retest}`}>Retest evidence</Link>
        <Button onClick={() => action(() => download(`research-findings/${item.id}/disclosure`, "disclosure-draft.json"))}>Download sanitized draft</Button></div>
    </section>)}
  </Panel>;
}
