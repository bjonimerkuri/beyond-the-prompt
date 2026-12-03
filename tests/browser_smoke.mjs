import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const directory = await mkdtemp(join(tmpdir(), "btp-e2e-"));
const children = [];
let socket;

async function eventually(check) {
  const deadline = Date.now() + 10000;
  while (Date.now() < deadline) {
    try { const value = await check(); if (value) return value; }
    catch (error) { if (Date.now() >= deadline) throw error; }
    await delay(100);
  }
  throw new Error("Browser smoke condition timed out");
}

function start(command, args, env = process.env) {
  const child = spawn(command, args, {env, stdio: ["ignore", "ignore", "inherit"]});
  children.push(new Promise(resolve => {
    child.once("exit", resolve);
    child.once("error", error => { console.error(error.message); resolve(); });
  }));
  return child;
}

const processes = [];
try {
  const reserve = createServer();
  await new Promise(resolve => reserve.listen(0, "127.0.0.1", resolve));
  const port = reserve.address().port;
  await new Promise(resolve => reserve.close(resolve));
  const base = `http://127.0.0.1:${port}`;
  const env = {...process.env, BTP_DATA: join(directory, "data"), BTP_OPENROUTER_ENABLED: "0"};
  processes.push(start("python3", ["-m", "uvicorn", "services.api.main:app", "--host",
    "127.0.0.1", "--port", String(port), "--no-access-log", "--no-proxy-headers"], env));
  await eventually(async () => (await fetch(base)).ok);
  const profile = join(directory, "browser");
  processes.push(start(process.env.BTP_CHROME ?? "google-chrome", ["--headless",
    "--disable-background-networking", "--disable-sync", "--no-first-run",
    `--user-data-dir=${profile}`, "--remote-debugging-port=0", base]));
  const targets = await eventually(async () => {
    const [debugPort] = (await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n");
    return await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
  });
  socket = new WebSocket(targets.find(target => target.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true});
    socket.addEventListener("error", reject, {once: true});
  });
  let sequence = 0;
  async function evaluate(expression) {
    const id = ++sequence;
    const response = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error("Browser command timed out")), 5000);
      const listener = ({data}) => {
        const message = JSON.parse(data);
        if (message.id !== id) return;
        socket.removeEventListener("message", listener);
        clearTimeout(timeout);
        if (message.error || message.result.exceptionDetails) reject(Error(JSON.stringify(message)));
        else resolve(message.result.result.value);
      };
      socket.addEventListener("message", listener);
      socket.send(JSON.stringify({id, method: "Runtime.evaluate", params: {expression, returnByValue: true}}));
    });
    return response;
  }

  await eventually(() => evaluate("[...document.querySelectorAll('#cases label')].some(label => label.textContent.includes('builtin-secret v1'))"));
  await evaluate("document.querySelector('#generate').click()");
  await eventually(() => evaluate("document.querySelector('#editor').value.includes('custom-case')"));
  await evaluate("document.querySelector('#save').click()");
  await eventually(() => evaluate("[...document.querySelectorAll('#cases label')].some(label => label.textContent.includes('custom-case v1'))"));
  await evaluate(`[...document.querySelectorAll('#cases label')].find(label => label.textContent.includes('builtin-secret v1')).querySelector('input').click();
    document.querySelector('#mode').value = 'mock';
    document.querySelector('#approved').click();
    document.querySelector('#run').click();`);
  await eventually(() => evaluate("document.querySelectorAll('#evidence article').length === 3"));
  assert.equal(await evaluate("document.querySelector('#evidence').innerText.includes('mock-inference')"), true);
  await evaluate(`document.querySelector('#evidence textarea').value = 'PRIVATE_BROWSER_NOTE';
    document.querySelector('#evidence article button').click();`);
  await eventually(() => evaluate("document.querySelector('#evidence').innerText.includes('PRIVATE_BROWSER_NOTE')"));
  const run = await evaluate("document.querySelector('#history').value");
  const response = await fetch(`${base}/api/runs/${run}/public`, {headers: {"X-BTP-Local": "1"}});
  assert.equal(response.status, 200);
  const evidence = await response.text();
  assert(!evidence.includes("PRIVATE_BROWSER_NOTE"));
  assert(evidence.includes("mock-inference"));
  console.log("Browser end-to-end test passed");
} finally {
  socket?.close();
  for (const child of processes) child.kill();
  await Promise.all(children);
  await rm(directory, {recursive: true, force: true});
}
