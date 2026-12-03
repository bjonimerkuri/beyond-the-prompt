import { Activity, BookOpen, Braces, ChartNoAxesCombined, CircleDollarSign, ClipboardList,
  Database, FileText, FlaskConical, LayoutDashboard, MonitorPlay, PanelsTopLeft,
  Settings2, ShieldAlert, ShieldCheck } from "lucide-react";

export const sections = [
  {id:"overview", label:"Overview", group:"Workspace", icon:LayoutDashboard, detail:"Monitor evaluation activity and the state of your local research workspace."},
  {id:"applications", label:"Research Applications", group:"Workspace", icon:PanelsTopLeft, detail:"Inspect the reference application, registered scopes, and five offline case studies."},
  {id:"library", label:"Security Test Library", group:"Workspace", icon:BookOpen, detail:"Inspect, version, import, and export cases for the built-in fixture suite."},
  {id:"experiments", label:"Experiment Builder", group:"Workspace", icon:FlaskConical, detail:"Configure a reproducible evaluation and review its scope before approval."},
  {id:"runs", label:"Evaluation Runs", group:"Workspace", icon:Activity, detail:"Track queued, running, and completed evaluations."},
  {id:"comparison", label:"Model Comparison", group:"Analysis", icon:ChartNoAxesCombined, detail:"Compare completed runs with compatible experiment inputs."},
  {id:"findings", label:"Security Findings", group:"Analysis", icon:ShieldAlert, detail:"Review observed synthetic control failures and legitimate response mismatches."},
  {id:"evidence", label:"Evidence Viewer", group:"Analysis", icon:Database, detail:"Inspect persisted observations, trial outcomes, and immutable configuration snapshots."},
  {id:"source", label:"Source Code Review", group:"Analysis", icon:Braces, detail:"Review curated findings tied to first-party source digests."},
  {id:"retesting", label:"Remediation and Retesting", group:"Analysis", icon:ClipboardList, detail:"Track remediation guidance and link equivalent completed retests."},
  {id:"reports", label:"Reports", group:"Analysis", icon:FileText, detail:"Download private research records and sanitized public reports."},
  {id:"demo", label:"Presentation View", group:"Analysis", icon:MonitorPlay, detail:"Show a completed synthetic comparison using public evidence only."},
  {id:"providers", label:"Provider Configuration", group:"Settings", icon:Settings2, detail:"Inspect configured models, limits, and live-mode availability."},
  {id:"budget", label:"Budget and Usage", group:"Settings", icon:CircleDollarSign, detail:"Inspect reservations and settlement recorded in the local usage ledger."},
  {id:"security", label:"Security Settings", group:"Settings", icon:ShieldCheck, detail:"Review local trust boundaries and control gateway execution."},
] as const;
