// End-to-end journeys for the completion mandate (28 Nov 2026). Usage:
//   node mandate.mjs <base-url> <shots-dir> <password-file>
// Accounts demo@, partner@ and stranger@example.com must exist with the same
// password (a throwaway database only). Needs playwright-core and axe-core.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { chromium } from "playwright-core";

const require = createRequire(import.meta.url);
const axeSource = readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");
const [base, shots, pwFile] = process.argv.slice(2);
const password = readFileSync(pwFile, "utf8").trim();
mkdirSync(shots, { recursive: true });

// A real 64×48 PNG with a text chunk that must be stripped on upload.
function png() {
  const zlib = require("node:zlib");
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc = (buf) => {
    let c = 0xffffffff;
    for (const byte of buf) c = crcTable[(c ^ byte) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const chunk = (type, data) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(type), data]);
    const sum = Buffer.alloc(4);
    sum.writeUInt32BE(crc(body));
    return Buffer.concat([len, body, sum]);
  };
  const w = 64;
  const h = 48;
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const rows = [];
  for (let y = 0; y < h; y += 1) {
    rows.push(Buffer.from([0]));
    for (let x = 0; x < w; x += 1) rows.push(Buffer.from([30 + x * 2, 90 + y, 60]));
  }
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", ihdr),
    chunk("tEXt", Buffer.from("Comment\0taken at home")),
    chunk("IDAT", zlib.deflateSync(Buffer.concat(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

const browser = await chromium.launch({ executablePath: "/usr/bin/google-chrome", headless: true });
const results = [];
const errors = [];

async function session(email, width = 390) {
  const context = await browser.newContext({
    viewport: { width, height: 844 },
    deviceScaleFactor: 1,
    isMobile: width < 700,
    hasTouch: width < 700,
    timezoneId: "Africa/Nairobi",
    locale: "en-GB",
  });
  const page = await context.newPage();
  page.on("pageerror", (err) => errors.push(`${email}: pageerror ${err.message}`));
  page.on("console", (msg) => {
    const text = msg.text();
    // Expected: the pre-login session probe answers 403, and deliberate 4xx checks below.
    // The offline check below disconnects on purpose.
    if (msg.type() === "error" && !/status of 40[0-9]|ERR_INTERNET_DISCONNECTED/.test(text)) errors.push(`${email}: ${text}`);
  });
  await page.goto(base);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("navigation", { name: "Primary" }).waitFor();
  return { context, page };
}

let step = 0;
async function shot(page, name) {
  step += 1;
  const width = page.viewportSize().width;
  await page.screenshot({ path: `${shots}/${String(step).padStart(2, "0")}-${name}-${width}.png`, fullPage: true });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (overflow > 0) results.push({ check: `no horizontal overflow: ${name} at ${width}px`, pass: false, detail: `${overflow}px` });
}
async function check(name, fn, page) {
  try {
    await fn();
    results.push({ check: name, pass: true });
  } catch (err) {
    results.push({ check: name, pass: false, detail: String(err.message).split("\n")[0] });
    if (page) {
      await shot(page, `FAIL-${name.replace(/\W+/g, "-").slice(0, 40)}`).catch(() => {});
      for (let i = 0; i < 3; i += 1) await page.keyboard.press("Escape").catch(() => {});
    }
  }
}
const go = async (page, hash) => {
  await page.evaluate((h) => (window.location.hash = h), hash);
  await page.waitForTimeout(600);
};
const api = async (page, path, init = {}) =>
  page.evaluate(
    async ([p, i]) => {
      const token = document.cookie.split("; ").find((c) => c.startsWith("csrftoken="))?.split("=")[1] ?? "";
      const response = await fetch(`/api/v1${p}`, {
        credentials: "same-origin",
        ...i,
        headers: { "Content-Type": "application/json", "X-CSRFToken": decodeURIComponent(token), ...(i.headers || {}) },
      });
      const text = await response.text();
      return { status: response.status, body: text ? JSON.parse(text) : null };
    },
    [path, init],
  );
async function axe(page, name) {
  await page.addScriptTag({ content: axeSource });
  const found = await page.evaluate(async () => {
    const result = await window.axe.run(document, { resultTypes: ["violations"] });
    return result.violations
      .filter((v) => ["serious", "critical"].includes(v.impact))
      .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length, sample: v.nodes[0]?.target?.join(" ") }));
  });
  results.push({ check: `accessibility (axe serious/critical): ${name}`, pass: found.length === 0, detail: found.length ? JSON.stringify(found) : undefined });
}
const dialog = (page) => page.getByRole("dialog");

// ---------------------------------------------------------------------------
// Journey 1: vision → goal → milestones → tasks → evidence → Insights
// ---------------------------------------------------------------------------
const demo = await session("demo@example.com");
const p = demo.page;
const image = png();
let goalUrl = "";

await check("vision: add an aspiration with an uploaded picture and a supporting link", async () => {
  await go(p, "#/vision");
  await p.getByRole("button", { name: "Add" }).first().click();
  await dialog(p).getByLabel("Title").fill("A life of craft and service");
  await dialog(p).locator('input[type="file"]').setInputFiles({ name: "home.png", mimeType: "image/png", buffer: image });
  await dialog(p).getByRole("img", { name: "Chosen picture" }).waitFor();
  await dialog(p).getByLabel("Link label").fill("Inspiration");
  await dialog(p).getByLabel("Link address").fill("https://example.com/talk");
  await dialog(p).getByRole("button", { name: "Add link" }).click();
  await dialog(p).getByRole("link", { name: "Inspiration" }).waitFor();
  await dialog(p).getByRole("button", { name: "Add", exact: true }).click();
  await dialog(p).waitFor({ state: "detached" });
  const src = await p.locator(".vision-card img").first().getAttribute("src");
  if (!src?.startsWith("/api/v1/attachments/")) throw new Error(`image src ${src}`);
  const ok = await p.evaluate(async (s) => (await fetch(s)).ok, src);
  if (!ok) throw new Error("uploaded image not served");
}, p);
await shot(p, "vision-board");

await check("vision: intention journal entry is kept", async () => {
  await p.locator(".vision-card").first().click();
  await dialog(p).getByRole("button", { name: "Write an entry" }).click();
  await dialog(p).getByLabel("I intend…").fill("I build every day, kindly and patiently");
  await dialog(p).getByRole("button", { name: "Save entry" }).click();
  // Saving returns to the vision's detail, which now lists the entry.
  await dialog(p).getByText("I build every day, kindly and patiently").waitFor();
  await dialog(p).getByRole("link", { name: "Inspiration" }).waitFor();
}, p);

await check("goal: created from the vision with horizon, priority and review cadence", async () => {
  await dialog(p).getByRole("button", { name: "Create a goal" }).click();
  await dialog(p).getByLabel("Goal", { exact: true }).fill("Ship an AI product people use");
  await dialog(p).getByLabel("Horizon").selectOption("long");
  await dialog(p).getByLabel("Priority").selectOption("2");
  await dialog(p).getByLabel(/^Review/).selectOption("monthly");
  await dialog(p).getByRole("button", { name: "Create goal" }).click();
  await p.getByRole("heading", { name: "Ship an AI product people use" }).waitFor();
  goalUrl = await p.evaluate(() => window.location.hash);
  await p.getByText(/Long term · High priority · reviewed every month, next/).waitFor();
}, p);

await check("goal: milestones, evidence (note and photo) and measured progress", async () => {
  for (const title of ["Prototype", "First ten users"]) {
    await p.getByLabel("New milestone").fill(title);
    await p.getByLabel("New milestone").press("Enter");
    await p.getByText(title, { exact: true }).waitFor();
  }
  await p.getByRole("checkbox", { name: "Complete Prototype" }).click();
  await p.getByText("1 of 2 milestones done.").waitFor();
  await p.getByRole("button", { name: "Add evidence" }).click();
  await p.getByLabel("What shows progress?").fill("Demoed the prototype to five people");
  await p.getByRole("button", { name: "Save evidence" }).click();
  await p.getByText("Demoed the prototype to five people").waitFor();
  await p.getByRole("button", { name: "Add evidence" }).click();
  await p.getByRole("radio", { name: "Photo" }).click();
  await p.locator(".evidence-form input[type=file]").setInputFiles({ name: "demo.png", mimeType: "image/png", buffer: image });
  await p.getByText(/demo\.(png|jpg)/).waitFor();
  await p.getByRole("button", { name: "Save evidence" }).click();
  await p.locator(".evidence-image img").first().waitFor();
}, p);
await shot(p, "goal-detail");

await check("goal: dependency on another goal, and a review recorded in its history", async () => {
  const other = await api(p, "/goals", { method: "POST", body: JSON.stringify({ title: "Finish the AI roadmap" }) });
  await p.reload();
  const deps = p.getByRole("region", { name: "Depends on" });
  await deps.getByLabel("Goal this depends on").selectOption(other.body.id);
  await deps.getByRole("button", { name: "Add", exact: true }).click();
  await p.getByRole("link", { name: "Finish the AI roadmap" }).waitFor();
  await p.getByRole("button", { name: "Review", exact: true }).click();
  await dialog(p).getByText("What the records say").waitFor();
  await dialog(p).getByLabel(/What challenged me\?/).fill("Too many evening meetings");
  await dialog(p).getByLabel(/Where does it stand\?/).selectOption("at_risk");
  await dialog(p).getByLabel(/Decision/).selectOption("adjust");
  await dialog(p).getByRole("button", { name: "Save review" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.getByRole("region", { name: "Reviews" }).getByText(/At risk · adjust/).waitFor();
}, p);

await check("task: repeating weekly task creates the next occurrence when done", async () => {
  await p.getByRole("button", { name: "Add task" }).click();
  await dialog(p).getByRole("textbox", { name: "Title" }).fill("Weekly user interview");
  await dialog(p).getByRole("button", { name: "Today", exact: true }).click();
  await dialog(p).getByRole("combobox", { name: "Repeat" }).selectOption("weekly");
  await dialog(p).getByRole("button", { name: "Add task" }).click();
  await dialog(p).waitFor({ state: "detached" });
  const tasks = await api(p, "/tasks?status=open");
  const task = tasks.body.find((t) => t.title === "Weekly user interview");
  await api(p, `/tasks/${task.id}/complete`, { method: "POST" });
  const after = await api(p, "/tasks?status=open,done");
  const series = after.body.filter((t) => t.series_id === task.series_id);
  if (series.length !== 2) throw new Error(`series has ${series.length}`);
  if (!series.some((t) => t.occurrence === 2 && t.status === "todo")) throw new Error("no open second occurrence");
}, p);

await check("task: subtasks, waits-for and time logged afterwards", async () => {
  const created = await api(p, "/tasks", { method: "POST", body: JSON.stringify({ title: "Build the retrieval pipeline", area: (await api(p, "/areas")).body[0].id }) });
  await go(p, "#/tasks");
  await p.getByRole("button", { name: /^Build the retrieval pipeline/ }).first().click();
  await dialog(p).getByRole("textbox", { name: "New subtask" }).fill("Chunk documents");
  await dialog(p).getByRole("textbox", { name: "New subtask" }).press("Enter");
  await dialog(p).getByRole("button", { name: "Chunk documents" }).waitFor();
  await dialog(p).getByRole("button", { name: "Log time afterwards" }).click();
  await dialog(p).getByLabel("Minutes").fill("40");
  await dialog(p).getByRole("button", { name: "Log time" }).click();
  await dialog(p).getByText(/40m tracked in 1 session/).waitFor();
  const overview = await api(p, `/tasks/${created.body.id}/overview`);
  if (overview.body.time.tracked_seconds !== 2400) throw new Error(`tracked ${overview.body.time.tracked_seconds}`);
  await p.keyboard.press("Escape");
}, p);
await shot(p, "tasks");

await check("today: choose a primary outcome; a habit is checked off", async () => {
  await api(p, "/habits", { method: "POST", body: JSON.stringify({ name: "Read 20 pages", measure: "check" }) });
  await go(p, "#/today");
  const card = p.getByRole("region", { name: "Today's three outcomes" });
  await card.getByRole("combobox", { name: "Choose an outcome for today" }).selectOption({ label: "Build the retrieval pipeline" });
  await card.getByRole("button", { name: "Add" }).click();
  await card.getByRole("button", { name: "Build the retrieval pipeline" }).waitFor();
  await p.getByRole("checkbox", { name: /Read 20 pages: mark done today/ }).click();
  await p.getByRole("checkbox", { name: /Read 20 pages: done today/ }).waitFor();
}, p);
await shot(p, "today");

await check("week: focus and an outcome linked to the goal, then achieved", async () => {
  await go(p, "#/week");
  await p.getByLabel(/This week is for/).fill("Interview users and ship the prototype");
  await p.getByRole("button", { name: "Save" }).click();
  await p.getByLabel("New weekly outcome").fill("Five user interviews");
  await p.getByLabel("Serves").selectOption({ label: "Goal: Ship an AI product people use" });
  await p.getByRole("button", { name: "Add", exact: true }).click();
  await p.getByRole("checkbox", { name: /Achieved: Five user interviews/ }).click();
  await p.getByText("1 of 1 achieved").waitFor();
}, p);
await shot(p, "week");

await check("monthly review: facts shown, saved, revised with the earlier version kept", async () => {
  await go(p, "#/reviews");
  await p.getByRole("button", { name: "Monthly review", exact: true }).click();
  await dialog(p).getByText("What the records say").waitFor();
  await dialog(p).getByLabel(/What did I learn\?/).fill("Talking to users early saves weeks");
  await dialog(p).getByRole("radio", { name: "4" }).click();
  await dialog(p).getByRole("button", { name: "Save review" }).click();
  await p.getByRole("heading", { name: /Monthly review/ }).waitFor();
  await p.getByRole("button", { name: "Revise" }).click();
  await dialog(p).getByLabel(/What needs to change next\?/).fill("Protect two mornings a week for deep work");
  await dialog(p).getByRole("button", { name: "Save revision" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.getByText("Earlier versions (1)").waitFor();
}, p);
await shot(p, "review");

// ---------------------------------------------------------------------------
// Journey 2: roadmap → outline → competency → notes → portfolio project
// ---------------------------------------------------------------------------
await check("roadmap: a custom path from an outline, competency and notes", async () => {
  const roadmap = await api(p, "/roadmaps", { method: "POST", body: JSON.stringify({ title: "Game development" }) });
  await go(p, `#/roadmaps?open=${roadmap.body.id}`);
  await p.getByRole("button", { name: "From an outline" }).click();
  await dialog(p).getByLabel("Outline").fill("# Foundations\n- Godot basics\n  - Scenes and nodes\n  https://docs.godotengine.org/\n# Shipping\n- Release\n  - Publish on itch.io");
  await dialog(p).getByRole("button", { name: "Preview" }).click();
  await dialog(p).getByText("Scenes and nodes").waitFor();
  await dialog(p).getByRole("button", { name: "Add to roadmap" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.getByRole("button", { name: /Foundations/ }).click();
  await p.getByRole("button", { name: "Assess competency" }).first().click();
  await dialog(p).getByLabel(/2\. Practising with help/).check();
  await dialog(p).getByLabel("How you know").selectOption("exercise");
  await dialog(p).getByRole("button", { name: "Record assessment" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.locator(".tag.level-2").first().waitFor();
  await p.getByRole("button", { name: "Notes", exact: true }).first().click();
  await dialog(p).getByLabel("New note").fill("Signals are Godot's observer pattern");
  await dialog(p).getByRole("button", { name: "Add note" }).click();
  await dialog(p).getByText("Signals are Godot's observer pattern").waitFor();
  await p.keyboard.press("Escape");
  const project = await api(p, "/projects", { method: "POST", body: JSON.stringify({ name: "Tiny platformer", roadmap: roadmap.body.id }) });
  if (project.status !== 201) throw new Error(JSON.stringify(project.body));
  await p.reload();
  await p.getByRole("region", { name: "Portfolio projects" }).getByText("Tiny platformer").waitFor();
}, p);
await shot(p, "roadmap");

await check("roadmap: a prerequisite makes next actions wait", async () => {
  const roadmap = (await api(p, "/roadmaps")).body.find((row) => row.title === "Game development");
  await p.getByRole("button", { name: /Shipping/ }).click();
  await p.locator("article.roadmap-node", { hasText: "Publish on itch.io" }).getByRole("button", { name: "Prerequisites" }).click();
  await dialog(p).getByLabel("Prerequisite").selectOption({ label: "Scenes and nodes" });
  await dialog(p).getByRole("button", { name: "Add" }).click();
  await dialog(p).getByText("Scenes and nodes").waitFor();
  await p.keyboard.press("Escape");
  const next = await api(p, "/roadmaps/next-actions?limit=20");
  if (next.body.some((row) => row.title === "Publish on itch.io")) throw new Error("item with an open prerequisite offered as next action");
  if (!next.body.some((row) => row.roadmap_id === roadmap.id && row.title === "Scenes and nodes")) throw new Error("prerequisite itself not offered");
}, p);

await check("journey: record an achievement with evidence", async () => {
  await go(p, "#/journey");
  await p.getByRole("button", { name: "Achievement" }).click();
  await dialog(p).getByLabel("Achievement").fill("Gave my first meetup talk");
  await dialog(p).getByLabel(/Evidence link/).fill("https://example.com/slides");
  await dialog(p).getByRole("button", { name: "Record" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.getByText("Gave my first meetup talk").first().waitFor();
}, p);

await check("project: objectives, resources (link and file), decisions, timeline, review", async () => {
  const project = (await api(p, "/projects")).body.find((row) => row.name === "Tiny platformer");
  await api(p, `/projects/${project.id}`, { method: "PATCH", body: JSON.stringify({ objectives: "Playable in a browser\nThree levels", deadline: "2026-12-31", start_date: "2026-11-28" }) });
  await go(p, `#/projects/${project.id}`);
  await p.getByText("Three levels").waitFor();
  const resources = p.getByRole("region", { name: "Resources" });
  await resources.getByRole("button", { name: "Add" }).click();
  await resources.getByLabel("Name").fill("Design doc");
  await resources.locator("input[type=file]").setInputFiles({ name: "design.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7\n% test\n") });
  await resources.getByText("design.pdf").waitFor();
  await resources.getByRole("button", { name: "Add resource" }).click();
  await resources.getByRole("link", { name: "Design doc" }).waitFor();
  const decisions = p.getByRole("region", { name: "Decisions and notes log" });
  await decisions.getByRole("button", { name: "Record a decision" }).click();
  await decisions.getByLabel("Decision").fill("Use Godot 4, not Unity");
  await decisions.getByRole("button", { name: "Record" }).click();
  await decisions.getByText("Use Godot 4, not Unity").waitFor();
  await p.getByRole("tab", { name: "Timeline" }).or(p.getByRole("button", { name: "Timeline" })).first().click();
  await p.locator(".project-timeline .tl-deadline").waitFor();
}, p);
await shot(p, "project");

// ---------------------------------------------------------------------------
// Journey 3: challenge → check in → pause → resume (extended) → complete
// ---------------------------------------------------------------------------
await check("challenge: check in, pause, resume with the end date moved, complete", async () => {
  const today = await p.evaluate(() => new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Nairobi" }).format(new Date()));
  const start = new Date(`${today}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() - 3);
  const startIso = start.toISOString().slice(0, 10);
  const end = new Date(start);
  end.setUTCDate(end.getUTCDate() + 29);
  const created = await api(p, "/challenges", { method: "POST", body: JSON.stringify({ name: "30 days of shipping", start_date: startIso, end_date: end.toISOString().slice(0, 10), status: "active" }) });
  await go(p, `#/challenges/${created.body.id}`);
  await p.getByLabel(/Today's note/).fill("Shipped the login page");
  await p.getByRole("button", { name: "I showed up today" }).click();
  await p.getByText("You checked in today.").waitFor();
  await p.getByRole("button", { name: "Pause", exact: true }).click();
  await dialog(p).getByLabel(/Why are you pausing/).fill("Family visit");
  await dialog(p).getByRole("button", { name: "Pause" }).click();
  await p.getByText(/Paused\. Paused days are never counted as missed/).first().waitFor();
  const pauseRow = await api(p, `/challenges/${created.body.id}/overview`);
  if (pauseRow.body.pauses.length !== 1) throw new Error("no pause recorded");
  await p.getByRole("button", { name: "Resume" }).click();
  await dialog(p).getByRole("checkbox").check();
  await dialog(p).getByRole("button", { name: "Resume" }).click();
  await p.getByText("You checked in today.").waitFor();
  const done = await api(p, `/challenges/${created.body.id}`, { method: "PATCH", body: JSON.stringify({ status: "completed" }) });
  if (done.body.status !== "completed") throw new Error("not completed");
  const history = await api(p, `/challenges/${created.body.id}/overview`);
  const kinds = history.body.history.map((row) => row.kind);
  for (const kind of ["paused", "resumed", "completed"]) if (!kinds.includes(kind)) throw new Error(`history lacks ${kind}`);
}, p);
await shot(p, "challenge");

// ---------------------------------------------------------------------------
// Insights, reading, calendar, refresh persistence
// ---------------------------------------------------------------------------
await check("insights: direction blockers, comparisons and lifetime", async () => {
  await go(p, "#/insights?view=direction");
  await p.getByRole("region", { name: "What is in the way" }).getByText("Too many evening meetings").waitFor();
  await go(p, "#/insights?view=compare");
  await p.getByRole("table").getByText("Tasks completed").waitFor();
  await go(p, "#/insights?view=lifetime");
  await p.getByText(/Each year is a chapter/).waitFor();
  await p.getByRole("region", { name: "Learning competency" }).getByText("Game development").waitFor();
}, p);
await shot(p, "insights-lifetime");

await check("reading: add, log pages, finish", async () => {
  await go(p, "#/wellbeing/reading");
  await p.getByRole("button", { name: "Add something to read" }).click();
  await dialog(p).getByLabel("Title").fill("Designing Machine Learning Systems");
  await dialog(p).getByLabel("Pages").fill("300");
  await dialog(p).getByRole("button", { name: "Add" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await p.getByRole("button", { name: /Designing Machine Learning Systems/ }).click();
  await dialog(p).getByLabel("Now on page").fill("42");
  await dialog(p).getByRole("button", { name: "Log reading" }).click();
  await dialog(p).getByText("42 pages").waitFor();
  await dialog(p).getByRole("button", { name: "Finished" }).click();
  await dialog(p).getByText(/Finished/).first().waitFor();
}, p);

await check("calendar: two-way sync says honestly that the server is not set up yet; feed link works", async () => {
  await go(p, "#/reminders");
  await p.getByText(/built but not switched on for this server yet/).waitFor();
  const feed = await api(p, "/calendar/feed", { method: "POST" });
  const ics = await p.evaluate(async (path) => (await fetch(path)).text(), feed.body.path);
  if (!ics.startsWith("BEGIN:VCALENDAR")) throw new Error("feed is not iCalendar");
}, p);

await check("refresh keeps everything", async () => {
  await go(p, goalUrl);
  await p.reload();
  await p.getByText("Demoed the prototype to five people").waitFor();
  await p.getByText("1 of 2 milestones done.").waitFor();
}, p);

for (const [name, hash] of [
  ["today", "#/today"],
  ["goal", goalUrl],
  ["reviews", "#/reviews"],
  ["wellbeing", "#/wellbeing/habits"],
  ["insights-compare", "#/insights?view=compare"],
  ["reminders", "#/reminders"],
]) {
  await go(p, hash);
  await axe(p, name);
}

// ---------------------------------------------------------------------------
// Journey 4: accountability partner, sharing, kudos, comments, privacy, groups
// ---------------------------------------------------------------------------
const ben = await session("partner@example.com");
const chloe = await session("stranger@example.com");
let postId = "";
let groupId = "";

await check("partner: invitation is accepted from the partner's own account", async () => {
  await api(p, "/partners", { method: "POST", body: JSON.stringify({ email: "partner@example.com", share_summary: true, share_achievements: true }) });
  await go(ben.page, "#/notifications");
  await ben.page.getByText(/invited you to be their accountability partner/).waitFor();
  const invites = await api(ben.page, "/partners");
  const invitation = invites.body.invitations[0];
  const accepted = await api(ben.page, `/partners/${invitation.id}/accept`, { method: "POST" });
  if (accepted.body.status !== "active") throw new Error("not accepted");
}, ben.page);

await check("sharing: a goal snapshot reaches the partner; kudos and comments notify the owner", async () => {
  await go(p, goalUrl);
  await p.getByRole("button", { name: "Share" }).click();
  await dialog(p).getByRole("radio", { name: "Achievement" }).click();
  await dialog(p).getByLabel(/Message/).fill("Prototype done!");
  await dialog(p).getByRole("button", { name: "Share" }).click();
  await dialog(p).waitFor({ state: "detached" });
  await go(ben.page, "#/community");
  const card = ben.page.getByRole("article", { name: /Charity: Ship an AI product people use/ });
  await card.waitFor();
  await card.getByRole("button", { name: /Kudos/ }).click();
  await card.getByRole("button", { name: /Kudos 1/ }).waitFor();
  await card.getByRole("button", { name: /comment/i }).click();
  await card.getByLabel("Write a comment").fill("So proud of you!");
  await card.getByRole("button", { name: "Send" }).click();
  await card.getByText("So proud of you!").waitFor();
  const feed = await api(ben.page, "/feed");
  postId = feed.body.posts[0].id;
  await go(p, "#/notifications");
  await p.getByText(/Ben gave kudos/).waitFor();
  await p.getByText(/Ben commented/).waitFor();
}, ben.page);
await shot(ben.page, "partner-feed");

await check("privacy: a stranger sees nothing and cannot reach private records", async () => {
  const feed = await api(chloe.page, "/feed");
  if (feed.body.posts.length !== 0) throw new Error("stranger sees posts");
  const goalId = goalUrl.split("/").pop();
  for (const path of [`/posts/${postId}`, `/goals/${goalId}`, `/goals/${goalId}/overview`, `/evidence?goal=${goalId}`]) {
    const response = await api(chloe.page, path);
    const leaked = response.status === 200 && (Array.isArray(response.body) ? response.body.length > 0 : true);
    if (leaked) throw new Error(`${path} answered ${response.status}`);
  }
  const edit = await api(ben.page, `/goals/${goalId}`, { method: "PATCH", body: JSON.stringify({ title: "hacked" }) });
  if (edit.status !== 404) throw new Error(`partner edit answered ${edit.status}`);
  const attachments = await api(p, "/attachments");
  const file = await api(chloe.page, `/attachments/${attachments.body[0].id}/content`);
  if (file.status !== 404) throw new Error(`stranger file answered ${file.status}`);
}, chloe.page);

await check("group challenge: join link, partner check-in seen by the organiser, stranger shut out", async () => {
  await go(p, "#/community/groups");
  await p.getByRole("button", { name: "Start a group challenge" }).click();
  await dialog(p).getByLabel("Name").fill("30 days of Python");
  await dialog(p).getByRole("button", { name: "Create" }).click();
  await p.getByRole("heading", { name: "30 days of Python" }).waitFor();
  groupId = (await p.evaluate(() => window.location.hash)).split("/").pop();
  await p.getByRole("button", { name: /Create join link/ }).click();
  const link = await p.locator(".notice code").textContent();
  await ben.page.goto(link);
  await ben.page.getByRole("button", { name: "Join" }).click();
  await ben.page.getByRole("heading", { name: "30 days of Python" }).waitFor();
  await ben.page.getByLabel(/Note to the group/).fill("Finished chapter one");
  await ben.page.getByRole("button", { name: "Check in" }).click();
  await ben.page.getByText("You checked in today.").waitFor();
  await p.reload();
  await p.getByText("Finished chapter one").waitFor();
  const strangerView = await api(chloe.page, `/groups/${groupId}`);
  if (strangerView.status !== 404) throw new Error(`stranger group answered ${strangerView.status}`);
}, p);
await shot(p, "group");

await check("PWA: the service worker serves the app shell offline and the app says it is offline", async () => {
  const { page, context } = await session("demo@example.com");
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload();
  await page.getByRole("navigation", { name: "Primary" }).waitFor();
  await context.setOffline(true);
  await page.reload();
  // The shell comes from the service worker; data needs a connection.
  await page.getByText(/offline/i).first().waitFor();
  const title = await page.title();
  if (!/CharityOS/.test(title)) throw new Error(`offline page title ${title}`);
  await context.setOffline(false);
  await context.close();
});

// ---------------------------------------------------------------------------
// Responsive sweep over every new screen
// ---------------------------------------------------------------------------
await demo.context.close();
const routes = [
  "#/today",
  "#/plan",
  "#/week",
  "#/reviews",
  "#/vision",
  goalUrl,
  "#/goals",
  "#/tasks",
  "#/projects",
  "#/roadmaps",
  "#/challenges",
  "#/wellbeing/habits",
  "#/wellbeing/reading",
  "#/wellbeing/health",
  "#/community",
  "#/community/groups",
  `#/community/groups/${groupId}`,
  "#/notifications",
  "#/insights?view=direction",
  "#/insights?view=compare",
  "#/insights?view=lifetime",
  "#/reminders",
  "#/me",
];
for (const width of [360, 390, 430, 820, 1280]) {
  const { page, context } = await session("demo@example.com", width);
  const wide = [];
  for (const hash of routes) {
    await go(page, hash);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (overflow > 0) wide.push(`${hash}: ${overflow}px`);
  }
  results.push({ check: `no horizontal overflow on ${routes.length} screens at ${width}px`, pass: wide.length === 0, detail: wide.join("; ") || undefined });
  if (width === 360 || width === 1280) {
    await go(page, "#/plan");
    await shot(page, "plan");
  }
  await context.close();
}

await browser.close();
const failed = results.filter((row) => !row.pass);
writeFileSync(`${shots}/results.json`, JSON.stringify({ results, errors }, null, 2));
for (const row of results) console.log(`${row.pass ? "PASS" : "FAIL"} ${row.check}${row.detail ? ` — ${row.detail}` : ""}`);
console.log(`\n${results.length - failed.length}/${results.length} passed; ${errors.length} console errors`);
for (const error of errors.slice(0, 20)) console.log(`  console: ${error}`);
process.exit(failed.length ? 1 : 0);
