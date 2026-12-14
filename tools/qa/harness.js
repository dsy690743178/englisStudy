/*
 * Test harness for the single-file app.
 *
 * It extracts the app's inline script straight out of index.html, cuts the boot block
 * (that one needs a real DOM) and runs the rest inside a vm context with a small DOM
 * stub. The JavaScript under test is therefore the shipped JavaScript - never a
 * Python re-implementation that could drift away from it.
 *
 * Protocol: one JSON command per stdin line, one JSON reply per stdout line.
 * console output is pushed to stderr so stdout stays a clean protocol channel.
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");
const readline = require("readline");

const appPath = process.argv[2];
if (!appPath) {
  process.stderr.write("usage: node harness.js <path to index.html>\n");
  process.exit(2);
}

function fail(message) {
  process.stderr.write("harness: " + message + "\n");
  process.exit(2);
}

/* ---- extract the app script ---------------------------------------------- */

const html = fs.readFileSync(appPath, "utf8");
const blocks = [];
const scriptRe = /<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g;
let match;
while ((match = scriptRe.exec(html))) { blocks.push(match[1]); }

const main = blocks.find(function (block) {
  return block.indexOf("function normalizeAnswer") !== -1 &&
    block.indexOf("indexWordBank()") !== -1;
});
if (!main) { fail("could not find the app script in " + appPath); }

const openMarker = "(function () {";
const closeMarker = "})();";
const openIdx = main.indexOf(openMarker);
const closeIdx = main.lastIndexOf(closeMarker);
if (openIdx === -1 || closeIdx === -1) { fail("could not locate the app IIFE"); }

let body = main.slice(openIdx + openMarker.length, closeIdx);

const bootMarker = "/* ================= Boot ================= */";
const bootIdx = body.indexOf(bootMarker);
if (bootIdx === -1) { fail("could not locate the boot block"); }
body = body.slice(0, bootIdx);

/* The boot block is the only part that needs a real document. Everything above it
   is either pure logic or a top-level listener registration we stub out. */
const exportsBlock = [
  "",
  "  return {",
  "    normalizeAnswer: normalizeAnswer,",
  "    expandContractions: expandContractions,",
  "    isAnswerCorrect: isAnswerCorrect,",
  "    mistakeKey: mistakeKey,",
  "    questionKey: questionKey,",
  "    quizPlan: quizPlan,",
  "    buildQuizQuestions: buildQuizQuestions,",
  "    wordDatabase: wordDatabase,",
  "    meaningDatabase: meaningDatabase,",
  "    examDatabase: examDatabase,",
  "    ensureMeaningDatabase: ensureMeaningDatabase,",
  "    studyPoolFor: studyPoolFor,",
  "    questionIndex: questionIndex,",
  "    lookupQuestion: lookupQuestion,",
  "    buildEmojiOptions: buildEmojiOptions,",
  "    exampleHtml: exampleHtml,",
  "    thumbName: thumbName,",
  "    startStudy: startStudy,",
  "    startQuiz: startQuiz,",
  "    renderQuiz: renderQuiz,",
  "    finishQuiz: finishQuiz,",
  "    getResultState: function () { return resultState; },",
  "    getQuizSession: function () { return quizSession; },",
  "    resetRuntime: function () {",
  "      quizSession = null; studyState = null; resultState = null; view = \"home\";",
  "    },",
  "    newStudyQuestion: newStudyQuestion,",
  "    submitStudy: submitStudy,",
  "    handleStudyEmoji: handleStudyEmoji,",
  "    handleStudyMeaning: handleStudyMeaning,",
  "    handleQuizMeaning: handleQuizMeaning,",
  "    getStudyState: function () { return studyState; },",
  "    studyStatsSnapshot: studyStatsSnapshot,",
  "    cleanMistakeEntry: cleanMistakeEntry,",
  "    recordMistake: recordMistake,",
  "    collectMistakeQuestions: collectMistakeQuestions,",
  "    collectReviewQuestions: collectReviewQuestions,",
  "    localDict: localDict,",
  "    ensureLocalDict: ensureLocalDict,",
  "    localDictReady: function () { return localDictReady; },",
  "    localDefinition: localDefinition,",
  "    definitionHtml: definitionHtml,",
  "    normalizeDictEntry: normalizeDictEntry,",
  "    classifyResultItem: classifyResultItem,",
  "    summarizeResultItems: summarizeResultItems,",
  "    answerDiffHtml: answerDiffHtml,",
  "    cleanState: cleanState,",
  "    makeBackup: makeBackup,",
  "    parseBackup: parseBackup,",
  "    certificateCopyText: certificateCopyText,",
  "    fetchDefinition: fetchDefinition,",
  "    definitionWord: definitionWord,",
  "    setState: function (next) { state = next; },",
  "    getState: function () { return state; },",
  "    MAX_AGE: MAX_AGE",
  "  };",
  ""
].join("\n");

const source = "globalThis.__els = (function () {" + body + exportsBlock + closeMarker;

/* ---- DOM stub ----------------------------------------------------------- */

/* A tiny registry of elements, so a test can ask what a view rendered. The
   app looks its elements up by id, so an id keeps one element. */
const registry = {};

function stubElement(id) {
  const element = {
    id: id || "",
    style: {},
    dataset: {},
    classList: { add: function () {}, remove: function () {}, toggle: function () {} },
    setAttribute: function () {},
    getAttribute: function () { return null; },
    removeAttribute: function () {},
    appendChild: function () {},
    removeChild: function () {},
    addEventListener: function () {},
    removeEventListener: function () {},
    focus: function () {},
    hidden: false,
    textContent: "",
    innerHTML: "",
    value: ""
  };
  return element;
}

function elementFor(id) {
  if (!Object.prototype.hasOwnProperty.call(registry, id)) {
    registry[id] = stubElement(id);
  }
  return registry[id];
}

function querySelector(selector) {
  if (typeof selector === "string" && selector.charAt(0) === "#") {
    return elementFor(selector.slice(1));
  }
  return null;
}

const sandbox = {
  console: {
    log: function () { process.stderr.write(Array.prototype.join.call(arguments, " ") + "\n"); },
    warn: function () { process.stderr.write(Array.prototype.join.call(arguments, " ") + "\n"); },
    error: function () { process.stderr.write(Array.prototype.join.call(arguments, " ") + "\n"); }
  },
  document: {
    addEventListener: function () {},
    removeEventListener: function () {},
    querySelector: querySelector,
    querySelectorAll: function () { return []; },
    getElementById: function (id) { return elementFor(id); },
    createElement: function () { return stubElement(""); },
    createDocumentFragment: function () { return stubElement(""); },
    documentElement: {
      setAttribute: function () {},
      getAttribute: function () { return null; },
      removeAttribute: function () {},
      style: {}
    },
    body: stubElement("body")
  },
  window: {
    addEventListener: function () {},
    removeEventListener: function () {},
    matchMedia: function () { return { matches: false, addEventListener: function () {} }; },
    location: { href: "file:///index.html" },
    navigator: { onLine: true }
  },
  navigator: { onLine: true },
  localStorage: {
    getItem: function () { return null; },
    setItem: function () {},
    removeItem: function () {}
  },
  setTimeout: setTimeout,
  clearTimeout: clearTimeout,
  setInterval: setInterval,
  clearInterval: clearInterval
};
sandbox.globalThis = sandbox;
sandbox.self = sandbox;

vm.createContext(sandbox);
vm.runInContext(source, sandbox, { filename: "els-app.js" });

const app = sandbox.__els;
if (!app) { fail("the app script did not export its internals"); }

/* ---- helpers ------------------------------------------------------------ */

/* Where does each question live? The paper draws review questions from younger
   pools, so a paper at age 13 may contain a spelling question from age 7. Ages 6-18
   are asked for meaning in a paper, so those pools count as well. */
function sourceAgeMap() {
  const map = {};
  app.ensureMeaningDatabase();
  Object.keys(app.wordDatabase).forEach(function (age) {
    app.wordDatabase[age].forEach(function (question) {
      const key = app.questionKey(question);
      if (!Object.prototype.hasOwnProperty.call(map, key)) { map[key] = Number(age); }
    });
  });
  Object.keys(app.meaningDatabase).forEach(function (age) {
    app.meaningDatabase[age].forEach(function (question) {
      const key = app.questionKey(question);
      if (!Object.prototype.hasOwnProperty.call(map, key)) { map[key] = Number(age); }
    });
  });
  return map;
}

function summarize(question, ageMap) {
  const key = app.questionKey(question);
  const expected = question.type === "meaning" ? question.zh : question.answer;
  return {
    type: question.type,
    key: key,
    answer: question.answer,
    word: question.word || "",
    zh: question.zh || "",
    accept: question.accept || [],
    options: question.options || [],
    optionWords: question.optionWords || [],
    origin: question.origin || "",
    hasAnswerInOptions: (question.options || []).indexOf(expected) !== -1,
    srcAge: Object.prototype.hasOwnProperty.call(ageMap, key) ? ageMap[key] : null
  };
}

function defaultState(age, mistakes) {
  return {
    currentAge: age,
    certName: "",
    graduated: false,
    graduatedAt: 0,
    theme: "system",
    lang: "bilingual",
    mistakes: mistakes || {}
  };
}

function studySnapshot() {
  const state = app.getStudyState();
  const question = state ? state.question : null;
  return {
    question: question ? {
      type: question.type,
      word: question.word || "",
      zh: question.zh || "",
      answer: question.answer,
      accept: question.accept || [],
      options: question.options || [],
      optionWords: question.optionWords || [],
      origin: question.origin || "",
      example: question.example || "",
      exampleZh: question.exampleZh || ""
    } : null,
    qid: state ? state.qid : null,
    correct: state ? state.correct : false,
    stats: state ? app.studyStatsSnapshot() : null,
    statsHtml: elementFor("studyStats").innerHTML,
    card: elementFor("appCard").innerHTML,
    answerArea: elementFor("studyAnswerArea").innerHTML
  };
}

const commands = {
  ping: function () { return { ok: true }; },

  normalize: function (args) {
    return { ok: (args.items || []).map(function (item) { return app.normalizeAnswer(item); }) };
  },

  expand: function (args) {
    return { ok: (args.items || []).map(function (item) { return app.expandContractions(item); }) };
  },

  grade: function (args) {
    return {
      ok: (args.cases || []).map(function (item) {
        var question = {
          type: item.type || "spell",
          answer: item.answer,
          accept: item.accept || []
        };
        return app.isAnswerCorrect(question, item.input);
      })
    };
  },

  keys: function (args) {
    return {
      ok: (args.items || []).map(function (item) {
        return app.mistakeKey({ type: item.type, answer: item.answer });
      })
    };
  },

  plan: function (args) {
    return { ok: app.quizPlan(args.age) };
  },

  papers: function (args) {
    const ageMap = sourceAgeMap();
    const papers = [];
    for (let i = 0; i < (args.count || 1); i++) {
      app.setState(defaultState(args.age, args.mistakes));
      const questions = app.buildQuizQuestions();
      papers.push(questions.map(function (question) { return summarize(question, ageMap); }));
    }
    app.setState(null);
    return { papers: papers };
  },

  /* The mistake book as the app reads it: one entry in, one validated entry out. */
  cleanEntry: function (args) {
    return { ok: app.cleanMistakeEntry(args.raw) };
  },

  /* One answer in the mistake book: what recordMistake() leaves behind. */
  record: function (args) {
    app.setState(defaultState(args.age || 6, args.mistakes || {}));
    app.recordMistake(args.question, !!args.correct);
    const state = app.getState();
    const key = app.mistakeKey(args.question);
    const entry = state.mistakes && Object.prototype.hasOwnProperty.call(state.mistakes, key)
      ? state.mistakes[key] : null;
    app.setState(null);
    if (!entry) { return { ok: null }; }
    const snap = entry.snap;
    return { ok: {
      count: entry.count,
      dueAt: entry.dueAt,
      key: key,
      snap: snap ? {
        type: snap.type,
        word: snap.word || "",
        zh: snap.zh || "",
        answer: snap.answer,
        age: snap.age,
        origin: snap.origin || "",
        options: snap.options || []
      } : null
    } };
  },

  /* The review list in order: who is next in line. */
  reviewOrder: function (args) {
    app.setState(defaultState(args.age || 6, args.mistakes));
    const entries = app.collectReviewQuestions();
    const out = entries.map(function (entry) {
      return {
        key: entry.key,
        count: entry.count,
        dueAt: entry.dueAt,
        answer: entry.question.answer,
        due: !(entry.dueAt > Date.now())
      };
    });
    app.setState(null);
    return { ok: out };
  },

  /* The review slots of a paper: which mistakes a Challenge would actually ask. */
  duePicks: function (args) {
    app.setState(defaultState(args.age || 6, args.mistakes));
    const picks = app.collectMistakeQuestions(args.limit || 4, {});
    const out = picks.map(function (question) {
      return { type: question.type, answer: question.answer, word: question.word || "", zh: question.zh || "" };
    });
    app.setState(null);
    return { ok: out };
  },

  localDictReady: function () {
    return { ok: app.localDictReady() };
  },

  localDictSize: function () {
    app.ensureLocalDict();
    return { ok: Object.keys(app.localDict).length };
  },
  localDictWords: function () {
    app.ensureLocalDict();
    return { ok: Object.keys(app.localDict).sort() };
  },

  localKnown: function (args) {
    app.ensureLocalDict();
    return { ok: Object.prototype.hasOwnProperty.call(app.localDict, args.word) };
  },

  localEntry: function (args) {
    return { ok: app.localDefinition(args.word) };
  },

  definitionHtml: function (args) {
    return { ok: app.definitionHtml(args.entry, !!args.hideExample) };
  },

  normalizeDictEntry: function (args) {
    return { ok: app.normalizeDictEntry(args.data) };
  },

  classifyResultItem: function (args) {
    return { ok: app.classifyResultItem(args.item) };
  },

  summarizeResultItems: function (args) {
    return { ok: app.summarizeResultItems(args.items || []) };
  },

  answerDiffHtml: function (args) {
    return { ok: app.answerDiffHtml(args.given, args.answer, args.side || "given") };
  },

  cleanState: function (args) {
    return { ok: app.cleanState(args.raw) };
  },

  makeBackup: function (args) {
    app.setState(args.state || defaultState(6, {}));
    const backup = app.makeBackup();
    app.setState(null);
    return { ok: backup };
  },

  parseBackup: function (args) {
    return { ok: app.parseBackup(args.text) };
  },

  certificateText: function (args) {
    app.setState(args.state || defaultState(18, {}));
    const text = app.certificateCopyText();
    app.setState(null);
    return { ok: text };
  },

  /* The challenge as it is on screen: the rendered card for the first question
     of the demanded type (a review slot may come first in the shuffled paper). */
  quiz: function (args) {
    app.setState(defaultState(args.age, args.mistakes));
    app.startQuiz();
    const session = app.getQuizSession();
    let index = 0;
    if (session && args.type) {
      const found = session.questions.findIndex(function (q) { return q.type === args.type; });
      if (found !== -1) { index = found; }
    }
    if (session && index !== 0) {
      session.index = index;
      app.renderQuiz();
    }
    const question = session ? session.questions[session.index] : null;
    const reply = {
      question: question ? {
        type: question.type,
        answer: question.answer,
        zh: question.zh,
        word: question.word || "",
        origin: question.origin || "",
        options: question.options || []
      } : null,
      card: elementFor("appCard").innerHTML,
      index: session ? session.index : null,
      total: session ? session.questions.length : 0
    };
    app.resetRuntime();
    app.setState(null);
    return { ok: reply };
  },

  /* One answer on a challenge meaning question: what the paper records.
     pick: "correct" | "wrong" | an explicit label. */
  quizAnswer: function (args) {
    app.setState(defaultState(args.age, args.mistakes));
    app.startQuiz();
    const session = app.getQuizSession();
    const index = session ? session.questions.findIndex(function (q) {
      return q.type === "meaning";
    }) : -1;
    if (!session || index === -1) {
      app.resetRuntime();
      app.setState(null);
      return { ok: null };
    }
    session.index = index;
    const question = session.questions[index];
    const value = args.pick === "correct" ? question.zh
      : args.pick === "wrong" ? (question.options.filter(function (label) {
          return label !== question.zh;
        })[0] || "")
      : String(args.pick == null ? "" : args.pick);
    const button = stubElement("");
    button.getAttribute = function (name) {
      return name === "data-value" ? value : null;
    };
    app.handleQuizMeaning(button);
    const reply = {
      type: question.type,
      answer: question.answer,
      zh: question.zh,
      index: index,
      score: session.score,
      answered: session.answered,
      response: session.responses[index]
    };
    app.resetRuntime();
    app.setState(null);
    return { ok: reply };
  },

  /* Answer one recognition-only exam question inside a real Challenge paper.
     The due mistake is supplied by the test so the exam question is guaranteed
     to be in the review slots. */
  examQuizAnswer: function (args) {
    app.setState(defaultState(args.age, args.mistakes));
    app.startQuiz();
    const session = app.getQuizSession();
    const index = session ? session.questions.findIndex(function (q) {
      return q.type === "meaning" && q.origin === "exam";
    }) : -1;
    if (!session || index === -1) {
      app.resetRuntime();
      app.setState(null);
      return { ok: null };
    }
    session.index = index;
    const question = session.questions[index];
    const value = args.pick === "correct" ? question.zh
      : args.pick === "wrong" ? (question.options.filter(function (label) {
          return label !== question.zh;
        })[0] || "")
      : String(args.pick == null ? "" : args.pick);
    const button = stubElement("");
    button.getAttribute = function (name) {
      return name === "data-value" ? value : null;
    };
    app.handleQuizMeaning(button);
    const reply = {
      type: question.type,
      origin: question.origin,
      answer: question.answer,
      zh: question.zh,
      options: question.options || [],
      index: index,
      score: session.score,
      answered: session.answered,
      response: session.responses[index],
      card: elementFor("appCard").innerHTML
    };
    app.resetRuntime();
    app.setState(null);
    return { ok: reply };
  },

  /* Play a whole paper perfectly and let the app finish it: the perfect-run rule,
     the per-item recompute and the result view are all the app's own. */
  playPaper: function (args) {
    app.setState(defaultState(args.age, args.mistakes));
    app.startQuiz();
    const session = app.getQuizSession();
    if (!session) {
      app.resetRuntime();
      app.setState(null);
      return { ok: null };
    }
    session.questions.forEach(function (q, i) {
      const given = q.type === "meaning" ? q.zh : q.answer;
      session.responses[i] = given;
      if (q.type === "emoji" ? given === q.answer
        : q.type === "meaning" ? given === q.zh
        : app.isAnswerCorrect(q, given)) {
        session.score += 1;
      }
    });
    app.finishQuiz();
    const state = app.getState();
    const result = app.getResultState();
    const reply = {
      score: result ? result.score : null,
      passed: result ? result.passed : null,
      total: result ? result.items.length : 0,
      allCorrect: result ? result.items.every(function (item) { return item.correct; }) : false,
      types: result ? result.items.map(function (item) { return item.question.type; }) : [],
      age: state ? state.currentAge : null,
      graduated: state ? state.graduated : null,
      card: elementFor("appCard").innerHTML
    };
    app.resetRuntime();
    app.setState(null);
    return { ok: reply };
  },

  /* One definition lookup, as the app runs it: the built-in library first,
     then the cache, then a network call that never happens in the sandbox.
     Resolves to the entry or null, so a local hit is provably request-free. */
  localLookup: function (args) {
    return app.fetchDefinition(args.word).then(function (entry) {
      return { ok: entry ? {
        word: entry.word,
        phonetic: entry.phonetic || "",
        local: !!entry.local,
        pos: entry.meanings.length ? entry.meanings[0].partOfSpeech : "",
        lines: entry.meanings.length
          ? entry.meanings[0].lines.map(function (line) { return line.text; })
          : [],
        tags: entry.tags || [],
        collocations: entry.collocations || [],
        example: entry.example || null
      } : null };
    });
  },

  bank: function () {
    const levels = [];
    Object.keys(app.wordDatabase).forEach(function (age) {
      const entries = app.wordDatabase[age];
      const keys = {};
      const prompts = {};
      let acceptTotal = 0;
      let answerWords = 0;
      entries.forEach(function (entry) {
        keys[app.mistakeKey(entry)] = true;
        const prompt = entry.type === "emoji" ? entry.word : entry.zh;
        prompts[prompt] = (prompts[prompt] || 0) + 1;
        acceptTotal += (entry.accept || []).length;
        answerWords += String(entry.answer).split(/\s+/).filter(Boolean).length;
      });
      levels.push({
        age: Number(age),
        type: entries.length ? entries[0].type : null,
        count: entries.length,
        uniqueKeys: Object.keys(keys).length,
        acceptTotal: acceptTotal,
        avgAnswerWords: entries.length ? Math.round((answerWords / entries.length) * 10) / 10 : 0,
        duplicatePrompts: Object.keys(prompts).filter(function (prompt) { return prompts[prompt] > 1; })
      });
    });
    return { levels: levels, indexed: Object.keys(app.questionIndex).length };
  },

  /* The meaning bank, built lazily from the text bank: what a Challenge draws. */
  meaningBank: function () {
    app.ensureMeaningDatabase();
    const levels = [];
    Object.keys(app.meaningDatabase).forEach(function (age) {
      const entries = app.meaningDatabase[age];
      const bad = [];
      const seenAnswers = {};
      let duplicates = 0;
      entries.forEach(function (entry) {
        const options = entry.options || [];
        const identity = app.normalizeAnswer(entry.answer);
        if (seenAnswers[identity]) { duplicates += 1; }
        seenAnswers[identity] = true;
        if (options.length !== 4) { bad.push([entry.answer, "count"]); return; }
        if (options.indexOf(entry.zh) === -1) { bad.push([entry.answer, "answer"]); return; }
        if (new Set(options).size !== 4) { bad.push([entry.answer, "duplicate"]); }
      });
      levels.push({
        age: Number(age),
        type: entries.length ? entries[0].type : null,
        origin: entries.length ? entries[0].origin : null,
        count: entries.length,
        duplicates: duplicates,
        bad: bad
      });
    });
    return { levels: levels };
  },

  /* The curated recognition words as they reached the meaning bank. */
  examBank: function () {
    app.ensureMeaningDatabase();
    const levels = [];
    Object.keys(app.meaningDatabase).forEach(function (age) {
      const entries = app.meaningDatabase[age].filter(function (entry) {
        return entry.origin === "exam";
      });
      if (!entries.length) { return; }
      levels.push({
        age: Number(age),
        count: entries.length,
        entries: entries.map(function (entry) {
          return {
            type: entry.type,
            origin: entry.origin,
            age: entry.age,
            word: entry.word,
            zh: entry.zh,
            answer: entry.answer,
            options: entry.options || []
          };
        })
      });
    });
    return { levels: levels, total: levels.reduce(function (sum, level) {
      return sum + level.count;
    }, 0) };
  },

  /* The plain Study pool at one stage: typed bank plus recognition-only exam words. */
  studyPool: function (args) {
    const entries = app.studyPoolFor(args.age);
    return { ok: entries.map(function (entry) {
      return {
        type: entry.type,
        origin: entry.origin || "",
        word: entry.word || "",
        zh: entry.zh || "",
        answer: entry.answer,
        options: entry.options || []
      };
    }) };
  },

  entries: function (args) {
    const age = args.age;
    return {
      ok: (app.wordDatabase[age] || []).map(function (entry) {
        return {
          type: entry.type,
          word: entry.word || "",
          zh: entry.zh || "",
          answer: entry.answer,
          accept: entry.accept || [],
          options: entry.options || [],
          optionWords: entry.optionWords || [],
          example: entry.example || "",
          exampleZh: entry.exampleZh || "",
          hasAnswerInOptions: (entry.options || []).indexOf(entry.answer) !== -1
        };
      })
    };
  },

  /* The study room as it is on screen: the card before the learner answers,
     and the answer area afterwards. */
  study: function (args) {
    app.setState(defaultState(args.age || 6, args.mistakes));
    app.startStudy(args.seed);
    return { ok: studySnapshot() };
  },

  studyAnswer: function (args) {
    elementFor("studyInput").value = args.input == null ? "" : args.input;
    app.submitStudy();
    return { ok: studySnapshot() };
  },

  studyNext: function () {
    app.newStudyQuestion();
    return { ok: studySnapshot() };
  },

  studyEmoji: function (args) {
    const button = stubElement("");
    button.getAttribute = function (name) {
      return name === "data-value" ? args.value : null;
    };
    app.handleStudyEmoji(button);
    return { ok: studySnapshot() };
  },

  studyMeaning: function (args) {
    const button = stubElement("");
    button.getAttribute = function (name) {
      return name === "data-value" ? args.value : null;
    };
    app.handleStudyMeaning(button);
    return { ok: studySnapshot() };
  },

  exampleHtml: function (args) {
    return {
      ok: app.exampleHtml({
        answer: args.answer == null ? "" : args.answer,
        example: args.example == null ? "" : args.example,
        exampleZh: args.exampleZh == null ? "" : args.exampleZh
      })
    };
  },

  thumbName: function (args) {
    return { ok: app.thumbName(args.word) };
  }
};

/* ---- protocol loop ------------------------------------------------------ */

const rl = readline.createInterface({ input: process.stdin });
rl.on("line", function (line) {
  const text = line.trim();
  if (!text) { return; }
  let reply;
  try {
    const request = JSON.parse(text);
    const handler = commands[request.cmd];
    if (!handler) { throw new Error("unknown command: " + request.cmd); }
    reply = handler(request);
  } catch (error) {
    reply = { error: String((error && error.message) || error) };
  }
  if (reply && typeof reply.then === "function") {
    reply.then(function (settled) {
      process.stdout.write(JSON.stringify(settled) + "\n");
    }, function (error) {
      process.stdout.write(JSON.stringify({ error: String((error && error.message) || error) }) + "\n");
    });
    return;
  }
  process.stdout.write(JSON.stringify(reply) + "\n");
});
rl.on("close", function () { process.exit(0); });
