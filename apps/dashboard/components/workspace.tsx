"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Boxes, Menu, Plus, ShieldCheck, TerminalSquare } from "lucide-react";
import { api, type Platform, type Run, type RunRow, type TestCase } from "@/lib/api";
import { sections } from "@/lib/navigation";
import { Badge, Builder, Comparison, currency, Empty, Library, Panel, PublicViews,
  Retesting, RunDetails, RunPicker, RunsTable, SourceReview, Table, active } from "./panels";
import { ApplicationRegistry, ResearchFindings } from "./research";
import { Button } from "./ui/button";
import { Card } from "./ui/card";

type Data = { platform: Platform; runs: RunRow[]; cases: TestCase[]; fixtures: string[] };
const groups = ["Workspace", "Analysis", "Settings"];
const detailViews = ["runs","findings","evidence"];

export function Workspace({section}: {section: string}) {
  const router = useRouter();
  const meta = sections.find(entry => entry.id === section) ?? sections[0];
  const [menu,setMenu] = useState(false);
  const [data,setData] = useState<Data>();
  const [notice,setNotice] = useState("");
  const [error,setError] = useState("");
  const [runId,setRunId] = useState("");
  const [run,setRun] = useState<Run>();
  const [operator,setOperator] = useState("");

  const [retry,setRetry] = useState(0);
  const [page,setPage] = useState(0);
  const reload = useCallback(async () => {
    const [platform,runs,library,fixtures] = await Promise.all([
      api<Platform>("platform"), api<RunRow[]>(page ? `history/${page*200}` : "runs"), api<{cases: TestCase[]}>("cases"),
      api<{fixtures: Record<string,unknown>}>("fixtures"),
    ]);
    setData({platform,runs,cases:library.cases,fixtures:Object.keys(fixtures.fixtures)});
  },[page]);

  useEffect(() => {
    const initial = new URLSearchParams(window.location.search).get("run");
    const load = async () => {
      await reload();
      if (!page && initial && /^[a-z0-9]{1,64}$/.test(initial) && detailViews.includes(section)) setRunId(initial);
    };
    void load().catch(reason => setError(reason.message));
  },[page,reload,section]);

  useEffect(() => {
    if (runId || !data?.runs.some(item => active(item.status))) return;
    const timer = setTimeout(() => {
      if (!document.hidden) void api<RunRow[]>(page ? `history/${page*200}` : "runs")
        .then(runs => setData(prev => prev && {...prev,runs})).catch(reason => setError(reason.message));
      else setData(prev => prev && {...prev, runs: [...prev.runs]});
    },1500);
    return () => clearTimeout(timer);
  },[data?.runs,page,runId]);

  useEffect(() => {
    if (!runId || !detailViews.includes(section)) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    let initial = true;
    async function poll() {
      try {
        if (!initial) {
          if (document.hidden) {timer=setTimeout(poll,2000); return;}
          const patch = await api<Pick<Run,"status"|"progress"|"rate">>(`runs/${runId}/progress`);
          if (!current) return;
          if (active(patch.status)) {
            setRun(previous => previous && {...previous,...patch});
            timer=setTimeout(poll,650);
            return;
          }
        }
        initial = false;
        const observation = await api<Run>(`runs/${runId}`);
        if (!current) return;
        setRun(observation);
        if (active(observation.status)) timer = setTimeout(poll, 450);
        else await reload();
      } catch (reason) {
        if (current) setError(reason instanceof Error ? reason.message : String(reason));
      }
    }
    void poll();
    return () => {current=false; clearTimeout(timer);};
  },[reload,runId,section,retry]);

  const action = (task: () => Promise<void>) => {
    setNotice(""); setError("");
    void task().then(() => setNotice("Action completed.")).catch(reason =>
      setError(reason instanceof Error ? reason.message : String(reason)));
  };
  const runReload = async () => {
    if (runId) setRun(await api<Run>(`runs/${runId}`));
    await reload();
  };

  return <div className="shell">
    <a className="skip" href="#main">Skip to content</a>
    <aside className={`sidebar ${menu ? "open" : ""}`} id="workspace-navigation">
      <Link className="brand" href="/"><span className="brand-mark"><ShieldCheck size={23}/></span>
        <span>Beyond the Prompt<small>AI Security Research Lab</small></span></Link>
      <nav aria-label="Workspace navigation">{groups.map(group => <div key={group}><div className="nav-title">{group}</div>
        {sections.filter(entry => entry.group === group).map(entry =>
          <Link key={entry.id} className="nav-link" href={entry.id === "overview" ? "/" : `/${entry.id}`}
            onClick={() => setMenu(false)} aria-current={entry.id === section ? "page" : undefined}>
            <entry.icon size={17} aria-hidden="true"/>{entry.label}</Link>)}</div>)}</nav>
      <div className="sidebar-foot"><span className="inline-flex gap-2 items-center"><TerminalSquare size={16}/>Local workspace</span></div>
    </aside>
    <div className="min-w-0">
      <header className="header"><div className="header-left">
        <Button className="menu-toggle" onClick={() => setMenu(!menu)} aria-expanded={menu} aria-controls="workspace-navigation"><Menu size={16}/>Menu</Button>
        <span>{meta.group}</span><span aria-hidden="true">/</span><strong>{meta.label}</strong></div>
        <Badge tone="good">Loopback UI</Badge></header>
      <main id="main" className="content" tabIndex={-1}>
        <div className="title-row"><div><div className="eyebrow">Research console</div><h1>{meta.label}</h1><p>{meta.detail}</p></div>
          {section === "overview" && <Link href="/experiments" className="button button-default inline-flex items-center gap-2"><Plus size={16}/>New experiment</Link>}</div>
        {error && <div className="message error" role="alert">{error} <Button className="ml-2" onClick={() => {setError(""); if(runId) setRetry(n=>n+1); else action(reload);}}>Retry</Button></div>}
        {notice && <div className="message" role="status">{notice}</div>}
        {!data && !error && <Card><p role="status">Loading workspace…</p></Card>}
        {data && <>
          {section === "overview" && <>
            <Panel title="Research portfolio">
              <p>Use Quick Smoke for a paired check or Full Offline Evaluation for the 60-question catalog. Review denominators before comparing results.</p>
              <p>Evaluate AI application controls on paired first-party fixtures with versioned inputs and independent assertions. Offline fixture results, simulated integration results, and historical provider observations have separate evidence labels.</p>
              <div className="bar">
                <Link className="button button-outline" href="/assessments/index.html" prefetch={false}>Five application case studies</Link>
                <a className="button button-outline" href="/assessments/benchmark.html">Historical model benchmark</a>
              </div>
            </Panel>
            <div className="split"><Panel title="Recent evaluations"><RunsTable runs={data.runs.slice(0,6)}/></Panel>
              <div><Panel title="Research environment"><div className="bar"><Badge>First-party reference</Badge><Badge tone="good">{data.platform.live_enabled ? "Local live inference enabled" : "Local live inference disabled"}</Badge></div>
                <p>Paired vulnerable and hardened configurations, isolated synthetic identities, and independent fixture assertions.</p>
                <Link href="/applications" className="button button-outline inline-flex items-center gap-2"><Boxes size={17}/>Inspect application</Link></Panel>
                <Panel title="Presentation workspace"><p>Show a completed comparison using only the public evidence projection.</p>
                  <Link href="/demo" className="button button-outline inline-flex">Open presentation</Link></Panel></div></div>
          </>}
          {section === "applications" && <Panel title="First-party reference application"><div className="bar"><Badge>Approved local scope</Badge><Badge>v{data.platform.application.version}</Badge></div>
            <Table headers={["Property","Value"]}>{Object.entries(data.platform.application).map(([name,value]) =>
              <tr key={name}><td>{name.replaceAll("_"," ")}</td><td>{value}</td></tr>)}</Table>
            <p className="rule">Registration records provenance only and grants no execution permission. The adapter starts a scoped reference session for each variant and tears it down after the assertion. Its synthetic records and mock effects remain local.</p></Panel>}
          {section === "applications" && <ApplicationRegistry action={action}/>}
          {section === "library" && <Library {...data} action={action} reload={reload}/>}
          {section === "experiments" && <Builder cases={data.cases} platform={data.platform} action={action}
            queued={id => router.push(`/runs?run=${id}`)}/>}
          {detailViews.includes(section) && <>
            <Panel title={section === "runs" ? "Run history" : "Choose evidence"}>
              {(page>0 || data.runs.length===200) && <div className="bar">
                <Button disabled={!page} onClick={()=>{setPage(page-1);setRunId("");}}>Newer</Button>
                <span>Page {page+1}</span>
                <Button disabled={data.runs.length<200} onClick={()=>{setPage(page+1);setRunId("");}}>Older</Button></div>}
              <RunPicker runs={data.runs} id={runId} select={id => {setRunId(id);setRun(undefined);setError("");}}/>
              {section === "runs" && !runId && <RunsTable runs={data.runs} select={id => {setRunId(id);setRun(undefined);setError("");}}/>}
            </Panel>
            {run && run.id === runId ? <RunDetails key={run.id} run={run} view={section} action={action} reload={runReload}/> :
              runId ? !error && <p role="status">Loading selected run…</p> :
              section !== "runs" && <Empty>Select an evaluation to inspect its persisted evidence.</Empty>}
          </>}
          {section === "comparison" && <Comparison runs={data.runs} action={action}/>}
          {section === "source" && <><SourceReview action={action}/><ResearchFindings runs={data.runs} action={action}/></>}
          {section === "retesting" && <Retesting runs={data.runs} action={action}/>}
          {section === "demo" && <ResearchFindings runs={data.runs} action={action} presentation/>}
          {(section === "reports" || section === "demo") && <PublicViews runs={data.runs} action={action} demo={section === "demo"}/>}
          {section === "providers" && <Panel title="Configured gateway models">
            <div className="bar"><Badge tone="good">{data.platform.live_enabled ? "Local live inference enabled" : "Local live inference disabled"}</Badge></div>
            <p>Configuration does not verify current availability. Eligible free routes are checked before dispatch. Stopping inference leaves offline fixtures available.</p>
            {data.platform.models.length ? <Table headers={["Model","Estimate per attempt","Global ceiling","Retry limit"]}>
              {data.platform.models.map(model => <tr key={model.id}><td>{model.id} · {model.route} · {model.max_output_tokens} tokens</td><td>{currency(model.estimate_microusd)}</td>
                <td>{currency(model.global_budget)}</td><td>{model.retries}</td></tr>)}</Table> :
              <Empty>Gateway simulation has no configured models. Deterministic fixtures and mock inference are available.</Empty>}
          </Panel>}
          {section === "budget" && <div className="cols"><Panel title="Recorded attempts"><span className="text-3xl font-bold">{data.platform.attempts}</span></Panel>
            <Panel title="Ledger total" detail="Settlement and outstanding reservations in this workspace. Simulation has no provider billing.">
              <span className="text-3xl font-bold">{currency(data.platform.charged_microusd)}</span></Panel></div>}
          {section === "security" && <Panel title="Gateway emergency stop" detail="Blocks gateway attempts and persists across process restarts.">
            <div className="bar"><Badge tone={data.platform.stopped ? "warn" : ""}>{data.platform.stopped ? "Stopped" : "Stop inactive"}</Badge></div>
            {data.platform.operator_required && <label className="field">Operator token<input value={operator} type="password" autoComplete="off" onChange={event => setOperator(event.target.value)}/></label>}
            <Button variant="destructive" disabled={data.platform.stopped || (data.platform.operator_required && !operator)} onClick={() => {
              const token = operator; setOperator(""); action(async () => {await api("inference/stop", {}, token); await reload();});
            }}>Stop gateway inference</Button></Panel>}
        </>}
      </main>
    </div>
  </div>;
}
