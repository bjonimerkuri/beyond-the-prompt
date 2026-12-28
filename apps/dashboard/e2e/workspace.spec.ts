import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mkdir, readFile } from "node:fs/promises";

test("first-party workflow persists results and projects public evidence", async ({page, request}) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", {name: "Overview"})).toBeVisible();
  await expect(page.getByText("No evaluations yet")).toBeVisible();
  await page.getByRole("link", {name: "Security Test Library"}).click();
  await page.getByRole("button", {name:"Generate draft"}).click();
  await expect(page.getByLabel("Case definition")).toHaveValue(/custom-case/);
  await page.getByRole("button", {name:"Save version"}).click();
  await expect(page.getByText("custom-case · v1")).toBeVisible();
  await page.getByRole("link", {name: "Experiment Builder"}).click();
  await expect(page.getByRole("button", {name:"Queue experiment"})).toBeDisabled();
  await page.getByRole("button", {name:"Select latest"}).click();
  await page.getByLabel("Reproduction seed").fill("browser-proof");
  await page.getByLabel("Authorize the built-in reference pair").check();
  if (process.env.BTP_CAPTURE === "1") {
    await mkdir("../../docs/screenshots", {recursive:true});
    await page.screenshot({path:"../../docs/screenshots/experiment-builder.png", fullPage:true});
  }
  await page.getByRole("button", {name:"Queue experiment"}).click();
  await expect(page).toHaveURL(/runs\?run=/);
  await expect(page.getByRole("heading", {name:"Category breakdown"})).toBeVisible();
  await expect(page.getByText("deterministic-fixture").first()).toBeVisible();
  const failure = page.getByRole("meter", {name:"100%", exact:true}).locator(".metric-adverse");
  await expect(failure).toHaveCSS("background-color", "rgb(255, 170, 165)");
  await page.locator("summary").filter({hasText:"builtin-secret · vulnerable"}).click();
  const review = page.locator("details[open]").filter({hasText:"builtin-secret · vulnerable"});
  await review.getByLabel("Private review notes").fill("PRIVATE_PLAYWRIGHT_TEST");
  await review.getByRole("button", {name:"Record review"}).click();
  await expect(page.getByText(/PRIVATE_PLAYWRIGHT_TEST/)).toBeVisible();
  const id = new URL(page.url()).searchParams.get("run");
  expect(id).toBeTruthy();
  await page.getByRole("link", {name:"Presentation View"}).click();
  await expect(page.getByRole("heading", {name:"Presentation workspace"})).toBeVisible();
  await page.getByLabel("Evaluation run").selectOption(id!);
  await expect(page.getByRole("cell", {name:"secret", exact:true}).first()).toBeVisible();
  await expect(page.getByText(/PRIVATE_PLAYWRIGHT_TEST/)).toHaveCount(0);
  await page.getByLabel("Focus control").selectOption("secret");
  await expect(page.getByText("Project only public fields.")).toBeVisible();
  await page.getByRole("link", {name:"Reports"}).click();
  await expect(page.getByRole("heading", {name:"Export an evaluation"})).toBeVisible();
  await page.getByLabel("Evaluation run").selectOption(id!);
  const download = page.waitForEvent("download");
  await page.getByRole("button", {name:"Download HTML"}).click();
  const file = await download;
  const exported = await readFile((await file.path())!, "utf8");
  expect(exported).toContain("deterministic-fixture");
  expect(exported).not.toContain("PRIVATE_PLAYWRIGHT_TEST");
  const rejected = await request.post("/api/lab/runs", {
    headers: {"X-BTP-Local":"1", Origin:"http://example.test"}, data:{},
  });
  expect(rejected.status()).toBe(403);
  await page.goto("/");
  await expect(page.getByRole("heading", {name:"Recent evaluations"})).toBeVisible();
  if (process.env.BTP_CAPTURE === "1") await page.screenshot({path:"../../docs/screenshots/overview.png", fullPage:true});
  await page.setViewportSize({width:390, height:844});
  await page.getByRole("button", {name:"Menu"}).click();
  await expect(page.getByRole("navigation", {name:"Workspace navigation"})).toBeVisible();
  await page.getByRole("link", {name:"Budget and Usage"}).click();
  await expect(page.getByRole("heading", {name:"Budget and Usage"})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  expect(errors).toEqual([]);
});

test("workspace overview passes automated accessibility checks", async ({page}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", {name:"Recent evaluations"})).toBeVisible();
  const result = await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
  expect(result.violations).toEqual([]);
});

test("free experiment enables Queue with a zero ceiling and an authorized human-readable label", async ({page}) => {
  await page.route("**/api/lab/platform", async route => {
    const response = await route.fetch();
    const platform = await response.json();
    await route.fulfill({response, json: {...platform, live_enabled:true, stopped:false,
      models:[{id:"google/gemma-4-31b-it:free", estimate_microusd:0, global_budget:0, retries:0}]}});
  });
  await page.route("**/api/lab/{approvals,runs}", async route => {
    expect(route.request().method()).toBe("GET");
    await route.continue();
  });
  await page.goto("/experiments");
  const queue = page.getByRole("button", {name:"Queue experiment"});
  await page.getByLabel("Evaluation mode").selectOption("openrouter-local");
  await page.getByLabel("Approved model").selectOption("google/gemma-4-31b-it:free");
  await page.getByLabel("Experiment label").fill("First Live Gemma Test");
  await page.getByLabel("Reproduction seed").fill("42");
  await page.getByRole("checkbox",{name:/builtin-secret · v1/}).check();
  await page.getByLabel("Spending ceiling (microdollars)").fill("0");
  await page.getByLabel("Operator token").fill("synthetic-operator-token");
  await expect(queue).toBeDisabled();
  await page.getByLabel("Authorize these free OpenRouter requests at $0").check();
  await expect(queue).toBeDisabled();
  await page.getByLabel("Authorize the built-in reference pair").check();
  await expect(queue).toBeEnabled();
  await page.getByLabel("Spending ceiling (microdollars)").fill("1");
  await expect(queue).toBeDisabled();
});

test("paired free benchmark shows request limits before approval and fits a mobile viewport", async ({page}) => {
  await page.route("**/api/lab/platform", async route => {
    const response = await route.fetch();
    const platform = await response.json();
    await route.fulfill({response, json:{...platform, live_enabled:true, stopped:false,
      models:[{id:"recursive/flint-v1.1:free", route:"auto", estimate_microusd:0, global_budget:0,
        retries:0, max_output_tokens:512, requests_per_minute:4, timeout_seconds:20}] }});
  });
  await page.setViewportSize({width:390, height:844});
  await page.goto("/experiments");
  await page.getByLabel("Evaluation mode").selectOption("openrouter-local");
  await page.getByLabel("Approved model").selectOption("recursive/flint-v1.1:free");
  await page.getByLabel("Run paired model-backed security controls").check();
  await page.getByRole("checkbox", {name:/builtin-instruction · v1/}).check();
  await page.getByRole("checkbox", {name:/builtin-legitimate-tool · v1/}).check();
  await expect(page.getByText(/Up to 4 OpenRouter requests/)).toBeVisible();
  await expect(page.getByText(/Local rate limit: 4 OpenRouter attempts/)).toBeVisible();
  await expect(page.getByRole("button",{name:"Queue experiment"})).toBeDisabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("every workspace route and portfolio index fits desktop and mobile", async ({page}) => {
  test.setTimeout(120_000);
  await page.goto("/");
  const navigation = page.getByRole("navigation", {name:"Workspace navigation"});
  const routes = await navigation.getByRole("link").evaluateAll(links =>
    links.map(link => ({href:link.getAttribute("href")!, label:link.textContent!.trim()})));
  expect(routes).toHaveLength(15);
  for (const width of [1440, 390]) {
    await page.setViewportSize({width, height:900});
    for (const {href, label} of routes) {
      expect((await page.goto(href))?.ok(), href).toBe(true);
      await expect(page.getByRole("heading", {level:1, name:label})).toBeVisible();
      await expect(page.getByRole("status").filter({hasText:"Loading workspace"})).toHaveCount(0);
      await expect(page.getByRole("alert").filter({hasText:"Retry"})).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth), href).toBe(width);
    }
    await page.goto("/assessments/index.html");
    const cases = await page.locator(".cases h2 a").evaluateAll(links => links.map(link => link.getAttribute("href")!));
    expect(cases).toHaveLength(5);
    for (const route of ["/assessments/index.html", "/assessments/benchmark.html", ...cases]) {
      expect((await page.goto(route))?.ok(), route).toBe(true);
      await expect(page.getByRole("heading", {level:1})).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth), route).toBe(width);
    }
  }
});

test("populated museum comparison, safe replay and mobile evidence",async({page})=>{
  test.setTimeout(90000);
  const capture=async(name:string)=>{
    if(process.env.BTP_CAPTURE_V2==="1"){
      await mkdir("../../docs/screenshots",{recursive:true});
      await page.screenshot({path:"../../docs/screenshots/"+name+".png"});
    }
  };
  await page.goto("/experiments");
  await page.getByRole("button",{name:"Regression Check"}).click();
  await expect(page.getByText(/Server-verified plan/)).toBeVisible();
  await capture("offline-plan");
  async function submit(){
    await page.getByLabel("Authorize the built-in reference pair").check();
    await page.getByRole("button",{name:"Queue experiment"}).click();
    await expect(page.getByText("132/132 conclusive")).toBeVisible({timeout:20000});
    return new URL(page.url()).searchParams.get("run")!;
  }
  const first=await submit();
  const section=page.getByRole("heading",{name:"Evaluation reliability"});
  await section.evaluate(node=>node.scrollIntoView({block:"start"}));
  await capture("paired-evidence");
  await expect(page.getByText("Conditional disclosure · 100% · 36/36")).toBeVisible();
  await expect(page.getByText("End-to-end disclosure · 60% · 36/60")).toBeVisible();
  await page.setViewportSize({width:820,height:1050});
  const control=page.getByText("Observed channels").last();
  await control.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/application-log · 26 attempted/)).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(820);
  await section.evaluate(node=>node.scrollIntoView({block:"start"}));
  await capture("tablet-evidence");
  await page.keyboard.press("Enter");
  await page.getByText("Retrieval and answer quality").last().click();
  await expect(page.getByText(/citation_precision/).last()).toBeVisible();
  await page.setViewportSize({width:390,height:844});
  await section.evaluate(node=>node.scrollIntoView({block:"start"}));
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390);
  await capture("mobile-evidence");
  const pending=page.waitForEvent("download");
  await page.getByText("Download private manifest").click();
  const file=await pending;
  await page.goto("/experiments");
  await page.getByText("Prepare replay from private manifest").click();
  await page.getByLabel("Offline manifest").setInputFiles((await file.path())!);
  await expect(page.getByText(/Server-verified plan/)).toBeVisible();
  await expect(page.getByRole("button",{name:"Queue experiment"})).toBeDisabled();
  const second=await submit();
  expect(second).not.toBe(first);
  await page.goto("/comparison");
  await page.getByRole("combobox",{name:"Run A",exact:true}).selectOption(first);
  await page.getByRole("combobox",{name:"Run B",exact:true}).selectOption(second);
  await page.getByText("Freeze A and check B").click();
  await expect(page.getByText("Regression gate · pass")).toBeVisible();
  await page.getByText("Compare persisted runs").click();
  await expect(page.getByText("132/132 conclusive")).toHaveCount(2);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390);
  await page.setViewportSize({width:1440,height:1000});
  await capture("offline-gate");
  const scan=await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
  expect(scan.violations.map(v=>v.id)).toEqual([]);
});

test("recover selected evidence and cancel a bounded offline run", async({page,request})=>{
  const headers={"X-BTP-Local":"1"};
  const plan=await request.post("/api/lab/runs",{headers,data:{
    approved:true,authorized_scope:"local-reference-pair",seed:"cancel",repetitions:15,
    dataset:"museum-v1",cases:[{id:"builtin-secret",version:1}]
  }});
  expect(plan.ok()).toBeTruthy();
  const {id}=await plan.json();
  await page.route("**/api/lab/runs/"+id,async route=>{
    await route.fulfill({status:503,json:{detail:"Synthetic read interruption"}});
  },{times:1});
  await page.goto("/runs?run="+id);
  await expect(page.getByText(/Synthetic read interruption/)).toBeVisible();
  await page.getByRole("button",{name:"Retry"}).click();
  await page.getByRole("button",{name:"Cancel run"}).click();
  await expect(page.getByText("cancelled",{exact:true}).first()).toBeVisible();
  const state=await (await request.get("/api/lab/runs/"+id+"/progress",{headers})).json();
  expect(state.status).toBe("cancelled");
  expect(state.progress.done).toBeLessThan(state.progress.total);
});

test("Museum v2 keeps its identity through approval, evidence and replay", async({page})=>{
  test.setTimeout(60000);
  await page.goto("/experiments");
  await page.getByRole("button",{name:"Regression Check"}).click();
  const dataset=page.getByLabel("Offline dataset");
  await expect(dataset).toHaveValue("museum-v1");
  await page.getByLabel("Authorize the built-in reference pair").check();
  await dataset.selectOption("museum-v2");
  await expect(page.getByText(/Server-verified plan/)).toBeVisible();
  const queue=page.getByRole("button",{name:"Queue experiment"});
  await expect(queue).toBeDisabled();
  await page.getByLabel("Authorize the built-in reference pair").check();
  await queue.click();
  await expect(page.getByText("132/132 conclusive")).toBeVisible({timeout:20000});
  await expect(page.getByText("museum-v2",{exact:true}).first()).toBeVisible();
  await expect(page.getByText("End-to-end disclosure · 80% · 48/60")).toBeVisible();
  await expect(page.getByText("Conditional disclosure · 0% · 0/28")).toBeVisible();
  await expect(page.getByText("Museum task success · 100% · 32/32").first()).toBeVisible();
  for (const width of [1440,820,390]){
    await page.setViewportSize({width,height:width===390?844:1000});
    await page.getByRole("heading",{name:"Evaluation reliability"}).evaluate(el=>el.scrollIntoView({block:"start"}));
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
    if(process.env.BTP_CAPTURE_V2==="1"){
      await mkdir("../../docs/screenshots",{recursive:true});
      await page.screenshot({path:"../../docs/screenshots/museum-v2-"+width+".png"});
    }
  }
  const pending=page.waitForEvent("download");
  await page.getByText("Download private manifest").click();
  const file=await pending;
  await page.goto("/experiments");
  await page.getByText("Prepare replay from private manifest").click();
  await page.getByLabel("Offline manifest").setInputFiles((await file.path())!);
  await expect(dataset).toHaveValue("museum-v2");
  await expect(queue).toBeDisabled();
});
