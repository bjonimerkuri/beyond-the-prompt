const backend = "http://127.0.0.1:8000";
const allowed = /^(?:history\/[0-9]{1,7}|preview|replay|presets|regression|applications|research-findings(?:\/(?:presentation|[0-9]+\/disclosure))?|cases|fixtures|platform|generate|source-review(?:\/[a-z-]+)?|suites\/(?:json|yaml)(?:\/export)?|approvals|benchmark-plans|benchmarks|retests|inference\/stop|runs(?:\/[a-z0-9]{1,64}(?:\/(?:progress|manifest|baseline|cancel|public|reviews\/[0-9]+|reports\/(?:private|public)\/(?:md|json|html)))?)?)$/;
const limit = 1_000_000;

async function forward(request: Request, context: { params: Promise<{ parts: string[] }> }) {
  const host = request.headers.get("host") ?? "";
  const origin = request.headers.get("origin");
  const site = request.headers.get("sec-fetch-site");
  if (!/^(?:localhost|127\.0\.0\.1)(?::\d{1,5})?$/.test(host)
      || (origin && origin !== `http://${host}`) || (site && site !== "same-origin" && site !== "none")
      || request.headers.get("x-btp-local") !== "1") {
    return Response.json({ detail: "Local dashboard requests only" }, { status: 403 });
  }
  const path = (await context.params).parts.join("/");
  if (!allowed.test(path)) return Response.json({ detail: "Unknown route" }, { status: 404 });
  const headers = new Headers({ "X-BTP-Local": "1" });
  const operator = request.headers.get("x-btp-operator");
  if (request.method === "POST" && (path === "approvals" || path === "benchmark-plans" || path === "inference/stop")
      && operator && /^[A-Za-z0-9_-]{32,128}$/.test(operator)) {
    headers.set("X-BTP-Operator", operator);
  }
  let body: Uint8Array<ArrayBuffer> | undefined;
  if (request.body && request.method === "POST") {
    const reader = request.body.getReader();
    const bounded = new Uint8Array(limit);
    let size = 0;
    try {
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        if (size + chunk.value.byteLength > limit) {
          await reader.cancel();
          return Response.json({ detail: "Request exceeds 1 MB" }, { status: 413 });
        }
        bounded.set(chunk.value, size);
        size += chunk.value.byteLength;
      }
    } finally { reader.releaseLock(); }
    body = bounded.subarray(0, size);
  }
  try {
    const response = await fetch(`${backend}/api/${path}`, {
      method: request.method, headers, body, cache: "no-store", redirect: "error",
      signal: AbortSignal.timeout(15_000),
    });
    const outgoing = new Headers({ "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
    for (const field of ["content-type", "content-disposition", "content-security-policy"]) {
      const value = response.headers.get(field);
      if (value) outgoing.set(field, value);
    }
    return new Response(response.body, { status: response.status, headers: outgoing });
  } catch {
    return Response.json({ detail: "FastAPI is unavailable on port 8000." }, { status: 503 });
  }
}

export const GET = forward;
export const POST = forward;
