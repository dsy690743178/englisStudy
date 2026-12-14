#!/usr/bin/env node
/* Real-browser check of the exam-word pilot (step 2B), driven through the
   Chrome DevTools protocol with no third-party dependency.

   It loads index.html the way a learner does, uses a throwaway Chrome profile
   (the real els_state is never touched), and walks four UI paths:

     Challenge  - an exam word appears, is graded by its Chinese label, and its
                  mistake is written as {count, snap:{origin:"exam"}, dueAt}
     Reload     - the mistake survives and the menu exposes Review
     Review     - the row shows the English prompt, the Chinese answer and due
                  tags; "Practise all" seeds Study with the same word
     Study      - the seeded word grades by label and the offline dictionary
                  answers it; plain Study also draws exam words

   Usage: node tools/qa/browser_check.mjs
   Screenshots and a sample age-13 backup land in tools/qa/cache/browser-check/.
*/
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUT = path.join(ROOT, "tools", "qa", "cache", "browser-check");
const CHROME = process.env.CHROME_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const VIEWPORT = { width: 430, height: 932, deviceScaleFactor: 2, mobile: false };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const screenshotFiles = [];
let network = [];
let exceptions = [];
let client = null;
let chrome = null;
let server = null;
let profileDir = null;

function fail(message) {
  const error = new Error(message);
  error.expected = true;
  throw error;
}

function ok(name, condition, detail) {
  if (!condition) {
    fail(name + (detail ? " — " + detail : ""));
  }
  console.log("PASS  " + name);
}

function examPilot() {
  const file = path.join(ROOT, "tools", "build", "curated", "exam_pilot.txt");
  const words = new Map();
  for (const raw of fs.readFileSync(file, "utf8").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) { continue; }
    const [age, word, zh] = line.split("|").map((part) => (part || "").trim());
    if (!age || !word || !zh) { continue; }
    words.set(word.toLowerCase(), { age: Number(age), word: word.toLowerCase(), zh });
  }
  return words;
}

/* ---------- static server ---------- */
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".webp": "image/webp",
  ".svg": "image/svg+xml"
};

function startServer() {
  return new Promise((resolve, reject) => {
    server = createServer((request, response) => {
      let pathname;
      try {
        pathname = decodeURIComponent(new URL(request.url, "http://local").pathname);
      } catch (err) {
        response.writeHead(400).end("bad request");
        return;
      }
      if (pathname === "/") { pathname = "/index.html"; }
      const file = path.normalize(path.join(ROOT, pathname));
      if (!file.startsWith(ROOT)) {
        response.writeHead(403).end("forbidden");
        return;
      }
      fs.readFile(file, (err, body) => {
        if (err) {
          response.writeHead(404).end("not found");
          return;
        }
        response.writeHead(200, {
          "content-type": MIME[path.extname(file).toLowerCase()] || "application/octet-stream",
          "cache-control": "no-store"
        });
        response.end(body);
      });
    });
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(server.address().port));
  });
}

/* ---------- Chrome DevTools protocol ---------- */
class Cdp {
  constructor(url) {
    this.url = url;
    this.nextId = 1;
    this.pending = new Map();
    this.handlers = new Map();
  }

  async open() {
    this.ws = new WebSocket(this.url);
    this.ws.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id) {
        const pending = this.pending.get(message.id);
        if (!pending) { return; }
        this.pending.delete(message.id);
        if (message.error) {
          pending.reject(new Error(message.error.message));
        } else {
          pending.resolve(message.result);
        }
        return;
      }
      for (const handler of this.handlers.get(message.method) || []) {
        handler(message.params);
      }
    });
    await new Promise((resolve, reject) => {
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("error", reject, { once: true });
    });
  }

  on(method, handler) {
    const list = this.handlers.get(method) || [];
    list.push(handler);
    this.handlers.set(method, list);
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
}

async function launchChrome(appUrl) {
  profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "els-browser-"));
  chrome = spawn(CHROME, [
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    "--mute-audio",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-sync",
    "--window-size=430,932",
    "--remote-debugging-port=0",
    "--user-data-dir=" + profileDir,
    appUrl
  ], { stdio: ["ignore", "ignore", "pipe"] });

  let stderr = "";
  chrome.stderr.on("data", (chunk) => { stderr += chunk.toString(); });

  const portFile = path.join(profileDir, "DevToolsActivePort");
  const deadline = Date.now() + 20000;
  let port = 0;
  while (Date.now() < deadline) {
    if (fs.existsSync(portFile)) {
      const lines = fs.readFileSync(portFile, "utf8").trim().split(/\r?\n/);
      port = Number(lines[0]);
      if (port > 0) { break; }
    }
    if (chrome.exitCode !== null) {
      throw new Error("Chrome exited early:\n" + stderr.slice(-2000));
    }
    await sleep(150);
  }
  if (!port) {
    throw new Error("Chrome did not expose a debugging port:\n" + stderr.slice(-2000));
  }

  const listDeadline = Date.now() + 15000;
  while (Date.now() < listDeadline) {
    try {
      const response = await fetch("http://127.0.0.1:" + port + "/json/list");
      const targets = await response.json();
      const page = targets.find((target) => target.type === "page" && target.url.startsWith(appUrl)) ||
        targets.find((target) => target.type === "page");
      if (page && page.webSocketDebuggerUrl) { return page.webSocketDebuggerUrl; }
    } catch (err) {
      /* the endpoint is not up yet */
    }
    await sleep(200);
  }
  throw new Error("could not find the page target");
}

/* ---------- page helpers ---------- */
async function evaluate(expression) {
  const result = await client.send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
    userGesture: true
  });
  if (result.exceptionDetails) {
    const details = result.exceptionDetails;
    const text = details.exception && details.exception.description
      ? details.exception.description.split("\n")[0]
      : details.text;
    throw new Error("page exception: " + text);
  }
  return result.result.value;
}

async function waitFor(expression, label, timeout = 10000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    if (await evaluate(expression)) { return; }
    await sleep(80);
  }
  throw new Error("timed out waiting for " + label);
}

async function click(selector) {
  await evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) { throw new Error("missing element: " + ${JSON.stringify(selector)}); }
    element.click();
    return true;
  })()`);
}

async function shot(name) {
  const result = await client.send("Page.captureScreenshot", {
    format: "png",
    fromSurface: true,
    captureBeyondViewport: true
  });
  const file = path.join(OUT, name);
  fs.writeFileSync(file, Buffer.from(result.data, "base64"));
  screenshotFiles.push(file);
  console.log("SHOT  " + file);
}

const HOME_READY = `document.readyState === 'complete' && !!document.querySelector('#appCard [data-action="start-quiz"]')`;

async function reloadHome() {
  await client.send("Page.reload", { ignoreCache: true });
  await waitFor(HOME_READY, "home after reload", 15000);
}

async function readSave() {
  return evaluate(`JSON.parse(localStorage.getItem('els_state') || 'null')`);
}

async function quizView() {
  return evaluate(`(() => {
    const card = document.getElementById('appCard');
    const panel = card.querySelector('.question-panel');
    const promptEl = panel && (panel.querySelector('.word-xl') || panel.querySelector('.prompt-en'));
    const speakEl = panel && panel.querySelector('.word-row [data-action="speak"]');
    const labels = panel ? [...panel.querySelectorAll('[data-action="quiz-meaning"]')] : [];
    return {
      title: (card.querySelector('#cardTitle') || {}).textContent || '',
      score: (card.querySelector('.score-chip') || {}).textContent || '',
      prompt: promptEl ? promptEl.textContent.trim() : '',
      promptClass: promptEl ? promptEl.className : '',
      isText: !!(panel && panel.querySelector('.option-grid.is-text')),
      labels: labels.map((button) => button.getAttribute('data-value')),
      optionTexts: panel ? panel.querySelectorAll('.option-text').length : 0,
      emoji: panel ? panel.querySelectorAll('[data-action="quiz-emoji"]').length : 0,
      input: !!(panel && panel.querySelector('#quizInput')),
      speak: speakEl ? speakEl.getAttribute('data-speak') : null
    };
  })()`);
}

async function quizFeedback() {
  return evaluate(`(() => {
    const feedback = document.getElementById('quizFeedback');
    const answer = feedback && feedback.querySelector('.answer');
    const next = document.getElementById('quizNext');
    const options = [...document.querySelectorAll('[data-action="quiz-meaning"], [data-action="quiz-emoji"]')];
    return {
      cls: feedback ? feedback.className : '',
      answer: answer ? answer.textContent.trim() : '',
      nextHidden: next ? next.hidden : null,
      allDisabled: options.length > 0 && options.every((button) => button.disabled)
    };
  })()`);
}

async function studyView() {
  return evaluate(`(() => {
    const panel = document.querySelector('#appCard .question-panel');
    const promptEl = panel && (panel.querySelector('.word-xl') || panel.querySelector('.prompt-en') ||
      panel.querySelector('.prompt-zh'));
    const speakEl = panel && panel.querySelector('.word-row [data-action="speak"]');
    const labels = panel ? [...panel.querySelectorAll('[data-action="study-meaning"]')] : [];
    return {
      prompt: promptEl ? promptEl.textContent.trim() : '',
      promptClass: promptEl ? promptEl.className : '',
      isText: !!(panel && panel.querySelector('.option-grid.is-text')),
      labels: labels.map((button) => button.getAttribute('data-value')),
      optionTexts: panel ? panel.querySelectorAll('.option-text').length : 0,
      input: !!(panel && panel.querySelector('#studyInput')),
      speak: speakEl ? speakEl.getAttribute('data-speak') : null
    };
  })()`);
}

async function reviewView() {
  return evaluate(`(() => {
    const rows = [...document.querySelectorAll('.result-item')].map((row) => {
      const prompt = row.querySelector('.result-prompt');
      const speak = row.querySelector('[data-action="speak"]');
      return {
        prompt: prompt ? prompt.textContent.trim() : '',
        promptLang: prompt ? prompt.getAttribute('lang') : null,
        text: row.textContent,
        tags: [...row.querySelectorAll('.result-tag')].map((tag) => tag.textContent.trim()),
        speak: speak ? speak.getAttribute('data-speak') : null
      };
    });
    const actions = [...document.querySelectorAll('.quiz-actions [data-action]')]
      .map((button) => button.getAttribute('data-action'));
    return { rows, actions };
  })()`);
}

async function definitionView() {
  return evaluate(`(() => {
    const slot = document.getElementById('studyDefinition');
    const head = slot && slot.querySelector('.definition-head');
    const glosses = slot ? [...slot.querySelectorAll('.definition-gloss')] : [];
    return {
      visible: !!(slot && !slot.hidden),
      loading: !!(slot && slot.querySelector('.definition-loading')),
      head: head ? head.textContent.trim() : '',
      glosses: glosses.map((gloss) => gloss.textContent.trim()),
      hasChinese: glosses.some((gloss) => /[\\u4e00-\\u9fff]/.test(gloss.textContent || ''))
    };
  })()`);
}

function hasChinese(text) {
  return /[\u4e00-\u9fff]/.test(text);
}

/* ---------- the check ---------- */
async function run(appUrl) {
  const pilot = examPilot();
  const pilotWords = new Set(pilot.keys());
  const history = [];

  await client.send("Page.enable");
  await client.send("Runtime.enable");
  await client.send("Network.enable");
  await client.send("Page.reload", { ignoreCache: true });
  await waitFor(HOME_READY, "home", 15000);

  let home = await evaluate(`(() => ({
    age: (document.getElementById('ageDisplay') || {}).textContent || '',
    cover: !!document.querySelector('#appCard img.cover'),
    reviewHidden: document.getElementById('navReview').hidden,
    challenge: !!document.querySelector('#appCard [data-action="start-quiz"]'),
    study: !!document.querySelector('#appCard [data-action="start-study"]')
  }))()`);
  ok("home loads with the default save (age 1)", /\b1\b/.test(home.age), home.age);
  ok("home keeps the cover illustration as decoration", home.cover);
  ok("home offers Study and Challenge", home.challenge && home.study);
  ok("no review entry before any mistake", home.reviewHidden === true);
  await shot("0-home-age1.png");

  await click('[data-action="start-quiz"]');
  await waitFor(`document.querySelectorAll('[data-action="quiz-emoji"]').length === 4`, "age-1 picture question");
  const age1 = await quizView();
  ok("age 1 still asks picture questions", age1.emoji === 4 && age1.labels.length === 0);
  ok("age 1 keeps its 20-question paper", /\/\s*20/.test(age1.score + " " + age1.title), age1.score);
  await evaluate(`document.querySelector('[data-action="quiz-emoji"]').click()`);
  await waitFor(`document.getElementById('quizFeedback').classList.contains('is-bad') ||
    document.getElementById('quizFeedback').classList.contains('is-good')`, "age-1 feedback");
  const firstFeedback = await quizFeedback();
  ok("a challenge answer locks the question", firstFeedback.allDisabled === true);

  await click('[data-action="quiz-exit"]');
  await waitFor(`!document.getElementById('confirmOverlay').hidden`, "exit confirmation");
  await click('[data-action="confirm-cancel"]');
  await waitFor(`document.getElementById('confirmOverlay').hidden`, "confirmation closed");
  ok("cancelling the exit keeps the paper open",
    await evaluate(`document.querySelectorAll('[data-action="quiz-emoji"]').length === 4`));
  await click('[data-action="quiz-exit"]');
  await waitFor(`!document.getElementById('confirmOverlay').hidden`, "exit confirmation again");
  await click('[data-action="confirm-ok"]');
  await waitFor(HOME_READY, "home after exit");

  /* Stage 13 is where the pilot lives; the throwaway profile makes this safe. */
  await evaluate(`localStorage.setItem('els_state', ${JSON.stringify(JSON.stringify({ currentAge: 13 }))}); true`);
  await reloadHome();
  home = await evaluate(`({ age: (document.getElementById('ageDisplay') || {}).textContent || '' })`);
  ok("the isolated profile can stand at stage 13", /\b13\b/.test(home.age), home.age);

  let found = null;
  let attempt = 0;
  for (attempt = 1; attempt <= 10 && !found; attempt += 1) {
    await click('[data-action="start-quiz"]');
    await waitFor(`document.querySelectorAll('[data-action="quiz-meaning"]').length === 4`, "meaning question");
    const view = await quizView();
    if (attempt === 1) {
      ok("a stage-13 paper holds 10 questions", /\/\s*10/.test(view.score + " " + view.title), view.score);
      ok("a stage-13 question is graded by four Chinese labels",
        view.labels.length === 4 && view.optionTexts >= 4 && view.labels.every(hasChinese));
    }
    if (pilotWords.has(view.prompt.toLowerCase())) {
      found = { ...view, attempt };
      break;
    }
    await click('[data-action="quiz-exit"]');
    await waitFor(`!document.getElementById('confirmOverlay').hidden`, "paper exit");
    await click('[data-action="confirm-ok"]');
    await waitFor(HOME_READY, "home between papers");
  }
  ok("an exam word appears in a real Challenge paper", !!found,
    "no pilot word in " + attempt + " papers");
  history.push({ step: "challenge", attempt, word: found.prompt, zh: pilot.get(found.prompt.toLowerCase()).zh });

  const exam = pilot.get(found.prompt.toLowerCase());
  ok("the exam prompt is the English word, not a sentence",
    found.promptClass === "word-xl" && !found.isText && !found.input,
    found.promptClass + " isText=" + found.isText);
  ok("the four labels are unique", new Set(found.labels).size === 4);
  ok("the correct Chinese label is offered", found.labels.includes(exam.zh), found.labels.join(" / "));
  ok("English never leaks into the labels",
    !found.labels.some((label) => label.toLowerCase() === found.prompt.toLowerCase()));
  ok("the audio button reads the English prompt", found.speak === found.prompt, found.speak);
  await shot("1-challenge-exam-question.png");

  const wrong = found.labels.find((label) => label !== exam.zh);
  await evaluate(`(() => {
    const button = [...document.querySelectorAll('[data-action="quiz-meaning"]')]
      .find((candidate) => candidate.getAttribute('data-value') === ${JSON.stringify(wrong)});
    if (!button) { throw new Error("wrong option not found"); }
    button.click();
    return true;
  })()`);
  await waitFor(`document.getElementById('quizFeedback').classList.contains('is-bad')`, "wrong feedback");
  const feedback = await quizFeedback();
  ok("a wrong pick shows the correct Chinese label", feedback.answer === exam.zh, feedback.answer);
  ok("the question locks after the first pick", feedback.allDisabled === true);
  ok("the next button appears", feedback.nextHidden === false);
  await shot("2-challenge-wrong-feedback.png");

  const saved = await readSave();
  const key = "meaning|" + found.prompt;
  const entry = saved.mistakes && saved.mistakes[key];
  ok("the mistake is saved as meaning|word", !!entry, Object.keys(saved.mistakes || {}).join(", "));
  ok("the saved mistake keeps count 1", entry.count === 1, String(entry.count));
  ok("the snapshot keeps origin exam", entry.snap.origin === "exam", entry.snap.origin);
  ok("the snapshot keeps the English prompt and the Chinese label",
    entry.snap.word === found.prompt && entry.snap.zh === exam.zh);
  ok("the snapshot keeps four labels",
    Array.isArray(entry.snap.options) && entry.snap.options.length === 4 &&
    entry.snap.options.includes(exam.zh));

  await click('[data-action="quiz-exit"]');
  await waitFor(`!document.getElementById('confirmOverlay').hidden`, "paper exit after mistake");
  await click('[data-action="confirm-ok"]');
  await waitFor(HOME_READY, "home with a saved mistake");

  await reloadHome();
  const afterReload = await readSave();
  ok("the exam mistake survives a reload", !!(afterReload.mistakes && afterReload.mistakes[key]));

  await click("#navToggle");
  await waitFor(`!document.getElementById('navMenu').hidden`, "page menu");
  ok("the menu exposes Review once a mistake exists",
    await evaluate(`document.getElementById('navReview').hidden === false`));
  await click("#navReview");
  await waitFor(`!!document.querySelector('.result-item')`, "review list");
  const review = await reviewView();
  ok("the review row shows the English word as the prompt",
    review.rows.length === 1 && review.rows[0].prompt === found.prompt, review.rows[0].prompt);
  ok("the review row shows the Chinese answer", review.rows[0].text.includes(exam.zh));
  ok("the review row carries two due tags", review.rows[0].tags.length === 2,
    review.rows[0].tags.join(" | "));
  ok("the review audio reads the English word", review.rows[0].speak === found.prompt);
  ok("review offers 'Practise all'", review.actions.includes("review-practice-all"));
  await shot("3-review-row.png");

  await click('[data-action="review-practice-all"]');
  await waitFor(`document.querySelectorAll('[data-action="study-meaning"]').length === 4`, "seeded study");
  const seated = await studyView();
  ok("practise-all seeds Study with the same exam word", seated.prompt === found.prompt, seated.prompt);
  ok("the seeded exam word is rendered as a word, not a sentence",
    seated.promptClass === "word-xl" && !seated.isText && !seated.input, seated.promptClass);
  ok("the seeded question keeps four unique Chinese labels",
    seated.labels.length === 4 && new Set(seated.labels).size === 4 &&
    seated.labels.every(hasChinese) && seated.labels.includes(exam.zh));

  await evaluate(`(() => {
    const button = [...document.querySelectorAll('[data-action="study-meaning"]')]
      .find((candidate) => candidate.getAttribute('data-value') === ${JSON.stringify(exam.zh)});
    if (!button) { throw new Error("correct option not found"); }
    button.click();
    return true;
  })()`);
  await waitFor(`document.getElementById('studyFeedback').classList.contains('is-good')`, "study correct");
  await waitFor(`(() => {
    const slot = document.getElementById('studyDefinition');
    return !!(slot && !slot.hidden && !slot.querySelector('.definition-loading') &&
      slot.textContent.trim().length > 0);
  })()`, "offline definition card", 12000);
  const definition = await definitionView();
  ok("the offline dictionary answers the exam word",
    definition.head.toLowerCase().includes(found.prompt) && definition.glosses.length > 0 && definition.hasChinese,
    definition.head);
  ok("the definition never touched the online dictionary",
    !network.some((url) => url.includes("dictionaryapi.dev")));
  await shot("4-study-exam-definition.png");

  await click('[data-action="back-home"]');
  await waitFor(HOME_READY, "home after seeded practice");
  const afterPractice = await readSave();
  ok("a correct answer clears the mistake entry",
    !afterPractice.mistakes || Object.keys(afterPractice.mistakes).length === 0,
    Object.keys(afterPractice.mistakes || {}).join(", "));
  ok("practice never moves the stage", afterPractice.currentAge === 13 && afterPractice.graduated === false);
  ok("the review entry disappears with the last mistake",
    await evaluate(`document.getElementById('navReview').hidden === true`));

  await click("#navToggle");
  await waitFor(`!document.getElementById('navMenu').hidden`, "page menu for study");
  await click("#navStudy");
  await waitFor(`!!document.querySelector('#appCard [data-action="new-word"]')`, "plain study");
  let studyHit = null;
  let draws = 0;
  for (draws = 1; draws <= 120 && !studyHit; draws += 1) {
    const view = await studyView();
    if (view.promptClass === "word-xl" && pilotWords.has(view.prompt.toLowerCase())) {
      studyHit = view;
      break;
    }
    await click('[data-action="new-word"]');
  }
  ok("plain Study draws exam words too (" + draws + " draws)", !!studyHit);
  ok("the Study exam question keeps four unique Chinese labels",
    studyHit.labels.length === 4 && new Set(studyHit.labels).size === 4 &&
    studyHit.labels.every(hasChinese) && !studyHit.isText);
  await shot("5-study-exam-question.png");
  history.push({ step: "plain-study", draws, word: studyHit.prompt });

  ok("no uncaught page exception was raised", exceptions.length === 0,
    exceptions.map((item) => item.split("\n")[0]).join(" | "));
  return history;
}

/* ---------- lifecycle ---------- */
function cleanup() {
  try { if (client && client.ws) { client.ws.close(); } } catch (err) { /* ignore */ }
  try { if (chrome && chrome.exitCode === null) { chrome.kill(); } } catch (err) { /* ignore */ }
  try { if (server) { server.close(); } } catch (err) { /* ignore */ }
  try {
    if (profileDir) { fs.rmSync(profileDir, { recursive: true, force: true }); }
  } catch (err) { /* Chrome may still hold a file */ }
}

async function main() {
  fs.mkdirSync(OUT, { recursive: true });
  const sample = {
    format: "english-life-simulator",
    version: 1,
    exportedAt: new Date().toISOString(),
    state: {
      currentAge: 13, certName: "", graduated: false, graduatedAt: 0,
      theme: "system", lang: "bilingual", mistakes: {}
    }
  };
  fs.writeFileSync(path.join(OUT, "state-age13-backup.json"), JSON.stringify(sample, null, 2));

  const port = await startServer();
  const appUrl = "http://127.0.0.1:" + port + "/index.html";
  const wsUrl = await launchChrome(appUrl);
  client = new Cdp(wsUrl);
  await client.open();
  client.on("Runtime.exceptionThrown", (params) => {
    const details = params.exceptionDetails;
    exceptions.push(details.exception && details.exception.description
      ? details.exception.description
      : details.text || "unknown exception");
  });
  client.on("Network.requestWillBeSent", (params) => {
    network.push(params.request.url);
  });
  await client.send("Emulation.setDeviceMetricsOverride", VIEWPORT);
  await client.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });

  const history = await run(appUrl);
  fs.writeFileSync(path.join(OUT, "result.json"), JSON.stringify({
    ok: true,
    appUrl,
    checkedAt: new Date().toISOString(),
    history,
    screenshots: screenshotFiles.map((file) => path.relative(ROOT, file)),
    requests: [...new Set(network)].filter((url) => !url.startsWith("http://127.0.0.1"))
  }, null, 2));
  console.log("\nAll browser checks passed.");
  console.log("Artifacts: " + OUT);
}

main().then(() => {
  cleanup();
  process.exit(0);
}).catch(async (error) => {
  console.error("\nFAIL  " + (error.expected ? error.message : error.stack));
  if (client) {
    try { await shot("failure.png"); } catch (err) { /* ignore */ }
    if (exceptions.length) {
      console.error("page exceptions:\n" + exceptions.join("\n"));
    }
  }
  try {
    fs.mkdirSync(OUT, { recursive: true });
    fs.writeFileSync(path.join(OUT, "failure.json"), JSON.stringify({
      error: error.message,
      exceptions,
      screenshots: screenshotFiles.map((file) => path.relative(ROOT, file))
    }, null, 2));
  } catch (err) { /* ignore */ }
  cleanup();
  process.exit(1);
});
