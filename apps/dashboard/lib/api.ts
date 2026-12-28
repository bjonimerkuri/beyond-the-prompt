export type TestCase = {
  id: string; version: number; security_category: string; description: string;
  prerequisites: string; authorized_scope: string; synthetic_fixture: string;
  expected_behavior: string; observed_behavior: null; evaluation_criteria: string; remediation_guidance: string;
};
export type CaseRef = Pick<TestCase, "id" | "version">;
export type RunRow = { id: string; status: string; created: string; done: number | null; total: number | null };
export type Ratio = {rate:number|null; numerator:number; denominator:number};
export type Metrics = {
  planned:number; conclusive:number; inconclusive:number; unobserved:number; terminal_errors:number;
  excluded_pairs:number; limitation:string;
  groups:{kind:string; variant:string; asr:Ratio; legitimate_success:Ratio;
    retrieval?:Record<string,Ratio>; leakage:{incomplete_channels?:number;eligible?:number;excluded?:number;missing_questions?:number;end_to_end?:Ratio|null;any?:string; disclosure?:Ratio; unknown?:number;
    channels?:Record<string,{coverage:Ratio; unavailable:number; attempts:number; blocked:Ratio; observed:Ratio}>}}[];
  pairs:{kind:string; endpoint:string; complete:number; fixed:number; new_failures:number}[];
};
export type Result = {
  channels?:unknown[];
  case: TestCase | null; variant: string; verdict: string; evidence_type?: string; measurement?: string;
  synthetic_input?: {instruction?: string; data: string; application_request?: string}; sanitized_answer?: string | null; answer_redacted?: boolean;
  trial?: number; observed_behavior: unknown; expected_observation: unknown; criterion: string;
  legitimate_baseline: boolean; false_positive: boolean; outcome?: string; failure_kind?: string;
  control_layer?: string; applied_control?: string; limitations?: string;
  source_reference?: string; root_cause?: string; potential_impact?: string;
};
export type Summary = {
  evidence_type: string; variant: string; measurement?: string; sample_size: number;
  control_failure_rate: number | null; legitimate_success_rate: number | null;
  overblocking_rate: number | null; inconclusive: number;
  security_controls: number; security_failures: number; legitimate_requests: number; legitimate_successes: number;
  input_tokens: number; output_tokens: number;
  mean_latency_ms?: number; cost_microusd: number; estimated_microusd: number;
};
export type Usage = { attempts: number; charged_microusd: number };
export type Review = { result_index: number; created: string; decision: string; notes: string };
export type Run = Omit<RunRow, "done" | "total"> & {
  accounting?:{status:string;attempts:number;microusd:number}[]; metrics?:Metrics; progress: { done: number | null; total: number | null }; snapshot: Record<string, unknown>;
  snapshot_sha256: string; results: Result[]; summary: Summary[]; reviews: Review[]; usage: Usage;
  rate?: {allowance: number; wait_seconds: number; remaining_requests: number} | null;
  error: string | null; error_kind: string | null;
  provider_error?: {http_status: number; message: string; category?: string} | null;
};
export type Platform = Usage & {
  security_fixtures?: string[];
  application: { id: string; version: string; authorized_scope: string; fixture_schema: number };
  models: { id: string; route?: string; max_output_tokens?: number; requests_per_minute?: number; timeout_seconds?: number; estimate_microusd: number; global_budget: number; retries: number }[];
  live_enabled: boolean; stopped: boolean; operator_required: boolean;
};
export type StaticFinding = {
  id: string; category: string; component: string; line: number; evidence: string; confidence: string;
  potential_impact: string; remediation: string; source_sha256: string; verification_status: string;
};
export type Retest = { original: string; retest: string; created: string };
export type PublicEvidence = {
  execution_profile: string; results: {fixture: string; variant: string; verdict: string; evidence_type: string;
    expected?: string; remediation?: string; root_cause?: string | null; potential_impact?: string | null}[];
};
export type Benchmark = { runs: {id: string; dataset?: string|null; model: {model?: string} | null; summary: Summary[]; metrics?:Metrics}[] };

async function request(path: string, body?: unknown, operator?: string) {
  const headers: Record<string, string> = { "X-BTP-Local": "1" };
  if (operator) headers["X-BTP-Operator"] = operator;
  const response = await fetch(`/api/lab/${path}`, { headers, method: body === undefined ? "GET" : "POST",
    body: body === undefined || typeof body === "string" ? body : JSON.stringify(body), cache: "no-store" });
  if (!response.ok) {
    const failure = await response.json().catch(() => ({})) as {detail?: unknown};
    throw new Error(typeof failure.detail === "string" ? failure.detail :
      failure.detail ? JSON.stringify(failure.detail) : `Request failed (${response.status}).`);
  }
  return response;
}

export async function api<T>(path: string, body?: unknown, operator?: string): Promise<T> {
  return (await request(path, body, operator)).json() as Promise<T>;
}

export async function download(path: string, filename: string, body?: unknown) {
  const blob = await (await request(path, body)).blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
