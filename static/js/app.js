/* Bujhi front end (plain JavaScript, no frameworks, no storage).
 *
 * All session state lives in the `state` object below, i.e. in browser memory only.
 * Refreshing or closing the tab resets it. Nothing is written to localStorage,
 * sessionStorage or cookies, and no inline styles or inline scripts are used.
 *
 * The verdict and the confidence sentence come from the BACKEND (Python code);
 * this file only displays them.
 *
 * Screens: home -> pick -> recall -> twist -> result (hints, re-test) -> progress
 *          home -> tour (guided demo with a sample student) -> result
 */
(function () {
  "use strict";

  const I18N = window.BujhiI18n;
  const t = I18N.t;

  // The judge demo is fixed by the project brief: concept C5, twist question T5a.
  const DEMO_CONCEPT_ID = "C5";
  const DEMO_TWIST_ID = "T5a";
  const VERDICT_ICON = { understood: "✓", memorized_maybe: "?", foundation_gap: "!" };
  const STATE_ICON = window.BujhiMap.icons;
  const NOT_A_REAL_MISCONCEPTION = ["none", "other"];
  const RESULT_DISCLOSURES = ["why", "misc", "answers", "disagree"];
  const REQUEST_TIMEOUT_MS = 60000;

  const state = {
    content: null,
    demo: [],
    fatal: null,
    usage: null,           // { limit, used, remaining } of the server-wide live-AI budget

    ui: "en",              // interface language: en | bn
    answerLang: "en",      // answer language: en | bn | banglish
    screen: "home",        // home | pick | recall | tour | twist | result | retest | progress
    demoMode: false,
    tourSampleId: null,    // the sample student shown in the guided demo
    tourStep: 1,           // 1 = familiar question, 2 = new situation (step 3 is the result screen)

    conceptId: null,
    recallQuestionId: null,
    twistQuestionId: null,
    recallAnswer: "",
    twistAnswer: "",
    confidence: 3,
    confidenceTouched: false,

    retestId: null,
    retestAnswer: "",
    retestConfidence: 3,
    retestTouched: false,

    sampleId: null,        // set when a saved sample was loaded on purpose
    result: null,
    currentAttempt: null,
    initialAttempt: null,
    isRetest: false,

    hints: null,
    hintIndex: 0,
    hintsLoading: false,
    hintNotice: null,
    hintSource: null,

    attempts: [],          // every result shown this session
    seenTwistIds: [],
    progressTab: "summary",
    open: {},              // which <details> are open, so re-rendering does not close them

    busy: false,
    error: null,
    pendingFocus: null
  };

  const appRoot = document.getElementById("app");
  const announcer = document.getElementById("announcer");
  let lastScreen = null;

  // ------------------------------------------------------------------ helpers
  /** Tiny DOM builder. Text is always inserted as text, never as HTML. */
  function h(tag, props) {
    const node = document.createElement(tag);
    if (props) {
      Object.keys(props).forEach(function (key) {
        const value = props[key];
        if (value === false || value === null || value === undefined) return;
        if (key === "class") node.className = value;
        else if (key === "value") node.value = value;
        else if (key.indexOf("on") === 0 && typeof value === "function") node.addEventListener(key.slice(2), value);
        else if (value === true) node.setAttribute(key, "");
        else node.setAttribute(key, value);
      });
    }
    for (let i = 2; i < arguments.length; i++) appendChildren(node, arguments[i]);
    return node;
  }

  function appendChildren(node, child) {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) { child.forEach(function (c) { appendChildren(node, c); }); return; }
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }

  function announce(message) {
    announcer.textContent = "";
    window.setTimeout(function () { announcer.textContent = message; }, 60);
  }

  function langAttr(code) { return code === "bn" ? "bn" : "en"; }
  function conceptById(id) { return state.content.concepts.find(function (c) { return c.id === id; }); }
  function conceptName(c) { return state.ui === "bn" ? c.name_bn : c.name; }
  function questionById(id) { return state.content.questions.find(function (q) { return q.id === id; }); }
  function questionsFor(conceptId, type) {
    return state.content.questions.filter(function (q) { return q.concept_id === conceptId && q.type === type; });
  }
  /** Question text in the ANSWER language (the backend publishes which field to use). */
  function questionText(q) { return q[state.content.question_text_field[state.answerLang]]; }
  function sampleById(id) { return state.demo.find(function (s) { return s.id === id; }); }
  function sampleLabel(sample) { return state.ui === "bn" ? sample.label_bn : sample.label_en; }
  function verdictLabel(v) { return t("verdict." + v); }
  function nextTwistId(conceptId) {
    const next = questionsFor(conceptId, "twist").find(function (q) { return state.seenTwistIds.indexOf(q.id) === -1; });
    return next ? next.id : null;
  }

  async function api(path, body) {
    const controller = new AbortController();
    const timer = window.setTimeout(function () { controller.abort(); }, REQUEST_TIMEOUT_MS);
    try {
      const options = { signal: controller.signal };
      if (body !== undefined) {
        options.method = "POST";
        options.headers = { "Content-Type": "application/json" };
        options.body = JSON.stringify(body);
      }
      const response = await fetch(path, options);
      let data = null;
      try { data = await response.json(); } catch (ignore) { data = null; }
      if (!response.ok) {
        const error = new Error(data && data.detail ? String(data.detail) : t("error.generic"));
        error.status = response.status;
        throw error;
      }
      return data;
    } catch (error) {
      if (error.status) throw error;
      const networkError = new Error(t("error.network"));
      networkError.status = 0;
      throw networkError;
    } finally {
      window.clearTimeout(timer);
    }
  }

  async function refreshUsage() {
    try { state.usage = await api("/api/usage"); } catch (ignore) { /* keep the last known value */ }
  }

  /** Latest result per concept, from the student's own (counted) attempts. */
  function conceptStates() {
    const states = {};
    state.attempts.forEach(function (a) { if (a.counts) states[a.conceptId] = a.verdict; });
    return states;
  }

  // ----------------------------------------------------------------- shared UI
  function button(label, onclick, kind, extra) {
    const props = { type: "button", "class": "btn btn-" + kind + (extra && extra["class"] ? " " + extra["class"] : ""), onclick: onclick };
    if (extra && extra.id) props.id = extra.id;
    if (extra && extra.disabled) props.disabled = true;
    return h("button", props, label);
  }

  function disclosure(key, title, body) {
    const node = h("details", { "class": "disclosure", open: !!state.open[key] },
      h("summary", null, title), h("div", { "class": "disclosure-body" }, body));
    node.addEventListener("toggle", function () { state.open[key] = node.open; });
    return node;
  }

  function progressBar(step) {
    const names = ["recall", "twist", "result"];
    const bar = h("div", { "class": "progress-bar", role: "img", "aria-label": t("step.label", { n: step, name: t("step." + names[step - 1]) }) });
    [1, 2, 3].forEach(function (n) { bar.append(h("span", { "class": n <= step ? "on" : false })); });
    return bar;
  }

  function errorLine() {
    return state.error ? h("p", { "class": "error", role: "alert", id: "form-error", tabindex: "-1" }, state.error) : null;
  }

  function usageWarning() {
    return state.usage && state.usage.remaining === 0 ? h("p", { "class": "note", role: "status" }, t("usage.warn")) : null;
  }

  function langToggle() {
    const group = h("div", { "class": "seg", role: "group", "aria-label": t("lang.label") });
    [["en", "EN"], ["bn", "বাংলা"]].forEach(function (pair) {
      const code = pair[0];
      group.append(h("button", {
        type: "button", id: "ui-lang-" + code, "class": "seg-btn",
        "aria-pressed": String(state.ui === code), lang: langAttr(code),
        onclick: function () { state.ui = code; state.pendingFocus = "ui-lang-" + code; render(); }
      }, pair[1]));
    });
    return group;
  }

  function renderShell() {
    document.getElementById("logo-home").setAttribute("aria-label", t("nav.home"));
    const actions = document.getElementById("topbar-actions");
    actions.replaceChildren();
    if (state.content && state.attempts.length && state.screen !== "progress") {
      actions.append(button(t("nav.progress"), function () { go("progress"); }, "text", { id: "nav-progress", "class": "btn-sm" }));
    }
    actions.append(langToggle());

    const about = h("details", { open: !!state.open.about },
      h("summary", null, t("about.summary")),
      h("p", null, t("about.privacy")), h("p", null, t("about.indicator")), h("p", null, t("about.draft")));
    about.addEventListener("toggle", function () { state.open.about = about.open; });
    document.getElementById("site-footer").replaceChildren(about);
    appRoot.classList.toggle("is-wide", state.screen === "progress");
  }

  // ------------------------------------------------------------------- screens
  function renderHome() {
    return h("section", { "class": "home" },
      h("p", { "class": "eyebrow" }, t("tagline")),
      h("h1", { "class": "display", "data-autofocus": true, tabindex: "-1" }, t("home.headline")),
      h("p", { "class": "lede" }, t("home.lede")),
      h("div", { "class": "home-actions" },
        button(t("home.start"), function () { go("pick"); }, "primary", { id: "start-learning", "class": "btn-lg" }),
        button(t("home.demo"), startJudgeDemo, "text", { id: "judge-demo" }))
    );
  }

  function renderPick() {
    const stateByConcept = conceptStates();
    const concepts = h("div", { "class": "choice-list" }, state.content.concepts.map(function (c) {
      const known = stateByConcept[c.id];
      return h("label", { "class": "choice" },
        h("input", { type: "radio", name: "concept", value: c.id, checked: state.conceptId === c.id, onchange: function () { state.conceptId = c.id; } }),
        h("span", { "class": "choice-body" },
          h("span", { "class": "choice-name" }, conceptName(c)),
          known ? h("span", { "class": "choice-meta" }, STATE_ICON[known] + " " + t("state." + known)) : null));
    }));

    const languages = h("div", { "class": "seg-radio" }, ["en", "bn", "banglish"].map(function (code) {
      return h("label", null,
        h("input", { type: "radio", name: "answer-lang", value: code, checked: state.answerLang === code, onchange: function () { state.answerLang = code; } }),
        h("span", null, t("pick.lang." + code)));
    }));

    const usage = state.usage
      ? h("p", { "class": "note", id: "usage-note" },
          state.usage.remaining > 0 ? t("pick.usage", { remaining: state.usage.remaining, limit: state.usage.limit }) : t("pick.usageNone"))
      : null;

    return h("div", { "class": "flow" },
      h("h1", { "class": "screen-title", "data-autofocus": true, tabindex: "-1" }, t("pick.title")),
      h("fieldset", { "class": "fieldset" }, h("legend", { "class": "sr-only" }, t("pick.title")), concepts),
      h("fieldset", { "class": "fieldset" },
        h("legend", null, t("pick.answerLang")), languages,
        h("p", { "class": "note", id: "banglish-note" }, t("pick.banglishNote"))),
      h("div", { "class": "actions" },
        button(t("btn.continue"), function () { beginSession(false); }, "primary", { id: "pick-continue", "class": "btn-lg btn-block-mobile" }),
        button(t("btn.back"), function () { go("home"); }, "text")),
      usage
    );
  }

  function answerField(id, value, onInput) {
    const max = state.content.max_answer_chars;
    const counter = h("span", { "class": "counter" + (value.length >= max * 0.8 ? "" : " is-quiet"), id: id + "-count" }, t("answer.count", { n: value.length, max: max }));
    const area = h("textarea", {
      id: id, rows: "6", maxlength: String(max), lang: langAttr(state.answerLang),
      placeholder: t("answer.hint"), "aria-describedby": id + "-count", value: value
    });
    area.addEventListener("input", function () {
      onInput(area.value);
      counter.textContent = t("answer.count", { n: area.value.length, max: max });
      counter.classList.toggle("is-quiet", area.value.length < max * 0.8);
    });
    return h("div", { "class": "field" }, h("label", { "for": id }, t("answer.label")), area, counter);
  }

  function confidenceControl(kind) {
    const valueKey = kind === "retest" ? "retestConfidence" : "confidence";
    const touchedKey = kind === "retest" ? "retestTouched" : "confidenceTouched";
    const id = "confidence-" + kind;
    const readout = h("output", { id: id + "-out", "class": "readout", "for": id });
    const input = h("input", {
      type: "range", id: id, min: "1", max: "5", step: "1", value: String(state[valueKey]),
      "aria-labelledby": id + "-legend", "aria-describedby": id + "-help " + id + "-out", disabled: state.busy
    });
    function update() {
      const v = Number(input.value);
      const touched = state[touchedKey];
      readout.textContent = touched ? I18N.num(v) + "/" + I18N.num(5) + " · " + t("confidence." + v) : t("confidence.unset");
      readout.classList.toggle("is-unset", !touched);
      input.classList.toggle("is-unset", !touched);
      input.setAttribute("aria-valuetext", touched ? I18N.num(v) + " / " + I18N.num(5) + ", " + t("confidence." + v) : t("confidence.unset"));
    }
    function touch() { state[valueKey] = Number(input.value); state[touchedKey] = true; update(); }
    input.addEventListener("input", touch);
    input.addEventListener("change", touch);
    input.addEventListener("pointerdown", touch);
    update();

    return h("fieldset", { "class": "fieldset confidence" },
      h("legend", { id: id + "-legend" }, t("confidence.label")),
      h("p", { "class": "note", id: id + "-help" }, t("confidence.help")),
      h("div", { "class": "slider-wrap" },
        input,
        h("div", { "class": "ticks", "aria-hidden": "true" }, [1, 2, 3, 4, 5].map(function (n) { return h("span", null, I18N.num(n)); })),
        h("div", { "class": "ends", "aria-hidden": "true" }, h("span", null, I18N.num(1) + " = " + t("confidence.1")), h("span", null, I18N.num(5) + " = " + t("confidence.5")))),
      readout
    );
  }

  function validateAnswer(text) {
    const trimmed = text.trim();
    if (!trimmed) return t("answer.empty");
    if (trimmed.length > state.content.max_answer_chars) return t("answer.tooLong", { max: state.content.max_answer_chars });
    return null;
  }

  /** Shared layout of the three question screens (recall, twist, re-test). */
  function questionScreen(o) {
    const concept = conceptById(o.question.concept_id);
    return h("div", { "class": "flow" },
      progressBar(o.step),
      h("div", null,
        h("p", { "class": "overline" }, conceptName(concept) + (o.tag ? " · " + o.tag : "")),
        h("h1", { "class": "question", "data-autofocus": true, tabindex: "-1", lang: langAttr(state.answerLang) }, questionText(o.question))),
      o.extra || null,
      answerField(o.fieldId, o.value, o.onInput),
      o.confidence ? confidenceControl(o.confidence) : null,
      o.confidence ? usageWarning() : null,
      errorLine(),
      state.busy ? h("p", { "class": "muted", role: "status" }, t("status.judging")) : null,
      h("div", { "class": "actions" },
        button(o.submitLabel, o.onSubmit, "primary", { id: o.submitId, "class": "btn-lg btn-block-mobile", disabled: state.busy }),
        button(t("btn.back"), o.onBack, "text", { disabled: state.busy })),
      o.confidence ? h("p", { "class": "note" }, t("privacy.inline")) : null
    );
  }

  function renderRecall() {
    return questionScreen({
      step: 1, question: questionById(state.recallQuestionId),
      extra: state.demoMode && !demoSamples().length ? h("p", { "class": "note" }, t("demo.unavailable")) : null,
      fieldId: "recall-answer", value: state.recallAnswer,
      onInput: function (v) { state.recallAnswer = v; state.sampleId = null; },
      submitLabel: t("btn.continue"), submitId: "recall-continue", onSubmit: submitRecall,
      onBack: function () { go(state.demoMode ? "home" : "pick"); }
    });
  }

  function renderTwist() {
    return questionScreen({
      step: 2, question: questionById(state.twistQuestionId), tag: t("twist.over"),
      fieldId: "twist-answer", value: state.twistAnswer,
      onInput: function (v) { state.twistAnswer = v; state.sampleId = null; },
      confidence: "main",
      submitLabel: t("btn.submit"), submitId: "get-result", onSubmit: function () { submitDiagnosis(false); },
      onBack: function () { go("recall"); }
    });
  }

  function renderRetest() {
    const savedRetest = state.sampleId
      ? state.demo.find(function (s) { return s.concept_id === state.conceptId && s.twist_question_id === state.retestId; })
      : null;
    return questionScreen({
      step: 2, question: questionById(state.retestId), tag: t("retest.over"),
      extra: savedRetest ? button(t("retest.loadSample"), function () { loadSample(savedRetest, true); }, "secondary", { id: "load-retest-sample", "class": "btn-sm" }) : null,
      fieldId: "retest-answer", value: state.retestAnswer,
      onInput: function (v) { state.retestAnswer = v; state.sampleId = null; },
      confidence: "retest",
      submitLabel: t("btn.submit"), submitId: "get-retest-result", onSubmit: function () { submitDiagnosis(true); },
      onBack: function () { go("result"); }
    });
  }

  // -------------------------------------------------------------------- result
  function pill(label, ok) {
    return h("span", { "class": "pill " + (ok ? "yes" : "no") },
      h("span", { "aria-hidden": "true" }, ok ? "✓" : "✗"), label + ": ", h("b", null, t(ok ? "compare.correct" : "compare.notCorrect")));
  }

  /** A compact row of labelled results. `ok` true / false shows a tick or cross plus words; null shows plain text. */
  function strip(items) {
    return h("div", { "class": "strip", role: "group" }, items.map(function (item) {
      const cls = item.ok === true ? " yes" : item.ok === false ? " no" : "";
      return h("div", { "class": "strip-item" + cls },
        h("span", { "class": "strip-label" }, item.label),
        h("span", { "class": "strip-value" },
          item.ok === null ? item.text : [h("span", { "aria-hidden": "true" }, item.ok ? "✓ " : "✗ "), t(item.ok ? "compare.correct" : "compare.notCorrect")]));
    }));
  }

  function provenanceRibbon(result, attempt) {
    if (attempt.source === "sample") {
      const sample = sampleById(attempt.sampleId);
      return h("div", { "class": "ribbon", role: "note" },
        h("strong", null, t("result.over.sample")),
        t("ribbon.sample", { label: sample ? sampleLabel(sample) : "" }));
    }
    const example = result.example;
    return h("div", { "class": "ribbon", role: "note" },
      h("strong", null, result.notice || t("result.over.fallback")),
      state.ui === "bn" ? h("p", { lang: "bn" }, t(result.fallback_reason === "limit_reached" ? "fallback.limit.bn" : "fallback.bn")) : null,
      example ? h("p", null, t("ribbon.fallback")) : null,
      example ? h("p", { "class": "quote", lang: langAttr(example.answer_language) }, "“" + example.twist_answer + "”") : null);
  }

  function comparison() {
    const first = state.initialAttempt;
    const second = state.currentAttempt;
    if (!first || !second || !second.counts) return null;
    const messageKey = first.twist_correct
      ? (second.twist_correct ? "compare.stayCorrect" : "compare.worse")
      : (second.twist_correct ? "compare.improved" : "compare.stayWrong");
    return h("div", null,
      h("p", { "class": "overline" }, t("compare.title")),
      strip([
        { label: t("compare.recall"), ok: first.recall_correct },
        { label: t("compare.first"), ok: first.twist_correct },
        { label: t("compare.new"), ok: second.twist_correct }]),
      h("p", { "class": "note" }, t(messageKey)));
  }

  function hintPanel(result) {
    const total = state.hints.length;
    const index = state.hintIndex;
    const isLast = index >= total - 1;
    const hintLang = langAttr(result.example ? result.example.answer_language : state.answerLang);
    const actions = h("div", { "class": "actions" });
    if (!isLast) actions.append(button(t("hints.next"), nextHint, "primary", { id: "next-hint", "class": "btn-block-mobile" }));
    else if (state.retestId || nextTwistId(state.conceptId)) actions.append(button(t("hints.newQuestion"), startRetest, "primary", { id: "start-retest", "class": "btn-block-mobile" }));
    else actions.append(h("p", { "class": "note" }, t("retest.none")));
    if (index > 0) actions.append(button(t("hints.prev"), prevHint, "text", { id: "prev-hint" }));

    return h("div", { "class": "flow-tight" },
      h("div", { "class": "hint", role: "group", "aria-labelledby": "hint-label" },
        h("p", { "class": "overline", id: "hint-label", tabindex: "-1" }, t("hints.label", { n: index + 1, total: total })),
        h("p", { "class": "hint-text", lang: hintLang }, state.hints[index])),
      state.hintSource !== "live" ? h("p", { "class": "note" }, state.hintNotice || t("hints.saved")) : null,
      actions);
  }

  /** The single next action. Plain help text first, then one primary button. */
  function nextStep(result) {
    if (state.isRetest) {
      return h("div", { "class": "actions" },
        button(t("next.progress"), function () { go("progress"); }, "primary", { id: "view-progress", "class": "btn-block-mobile" }),
        button(t("next.concept"), function () { go("pick"); }, "text"));
    }
    if (state.hintsLoading) return h("p", { "class": "muted", role: "status" }, t("hints.loading"));
    if (state.hints) return hintPanel(result);
    if (result.verdict === "understood") {
      return h("div", { "class": "flow-tight" },
        h("p", null, t("next.anotherHelp")),
        h("div", { "class": "actions" },
          button(t("next.another"), startRetest, "primary", { id: "try-another", "class": "btn-block-mobile" }),
          button(t("hints.get"), requestHints, "text", { id: "show-hints" })));
    }
    return h("div", { "class": "flow-tight" },
      h("p", null, t("next.hintHelp")),
      h("div", { "class": "actions" }, button(t("hints.get"), requestHints, "primary", { id: "show-hints", "class": "btn-block-mobile" })));
  }

  function answersDisclosure(result, attempt) {
    let recall;
    let twist;
    let title = t("answers.title");
    if (attempt.source === "fallback" && result.example) {
      recall = result.example.recall_answer;
      twist = result.example.twist_answer;
      title = t("answers.titleSample");
    } else {
      recall = state.recallAnswer;
      twist = state.isRetest ? state.retestAnswer : state.twistAnswer;
      if (attempt.source === "sample") title = t("answers.titleSample");
    }
    const lang = langAttr(result.example ? result.example.answer_language : state.answerLang);
    return disclosure("answers", title, [
      h("div", { "class": "answer-block" }, h("span", { "class": "overline" }, t("answers.recall")), h("p", { lang: lang }, recall)),
      h("div", { "class": "answer-block" }, h("span", { "class": "overline" }, t("answers.twist")), h("p", { lang: lang }, twist))
    ]);
  }

  function disagreeDisclosure(attempt) {
    if (attempt.source === "fallback") return null; // not the student's own result, nothing to disagree with
    return disclosure("disagree", t("disagree.title"), attempt.disagree
      ? [h("p", { role: "status", id: "disagree-note", tabindex: "-1" }, t("disagree.recorded")),
         button(t("disagree.undo"), function () { attempt.disagree = false; state.open.disagree = true; render(); }, "text", { "class": "btn-sm" })]
      : [button(t("disagree.button"), function () {
           attempt.disagree = true; state.open.disagree = true; state.pendingFocus = "disagree-note"; render();
         }, "secondary", { id: "disagree", "class": "btn-sm" })]);
  }

  /** The key learning point: the misconception's own insight (content.json), else a general one for the verdict. */
  function insightFor(result) {
    const known = result.misconception
      ? state.content.misconceptions.find(function (m) { return m.id === result.misconception.id; })
      : null;
    if (known) return state.ui === "bn" ? known.insight_bn : known.insight;
    return t("insight." + result.verdict);
  }

  /** The saved 'count it out' walk-through that comes with a demo sample. */
  function workedBlock(sample) {
    const worked = sample && sample.worked_example;
    if (!worked) return null;
    const lang = state.ui === "bn" ? "bn" : "en";
    return h("div", { "class": "worked" },
      h("p", { "class": "overline" }, worked.title[lang]),
      h("ol", { "class": "worked-steps" }, worked.lines.map(function (line) { return h("li", null, line[lang]); })),
      h("p", { "class": "worked-answer" }, worked.conclusion[lang]));
  }

  /** The explanation rows: what went well, where it broke down, why Bujhi says so, key insight. */
  function resultRows(result, attempt, you, sample) {
    const lang = langAttr(result.example ? result.example.answer_language : state.answerLang);
    const understood = result.verdict === "understood";
    const rows = [];

    let well = null;
    if (result.recall_correct && result.twist_correct) well = t(you ? "well.both.you" : "well.both.they");
    else if (result.recall_correct) well = t(you ? "well.recall.you" : "well.recall.they");
    else if (result.twist_correct) well = t(you ? "well.twist.you" : "well.twist.they");
    if (well) rows.push([t("row.well"), [h("p", null, well)]]);

    const feedback = [h("p", { lang: lang }, result.explanation)];
    if (result.evidence) {
      feedback.push(h("p", { "class": "quote", lang: lang }, "“" + result.evidence + "”"));
    }
    rows.push([t(understood ? "row.reasoning" : "row.broke"), feedback]);

    const why = [h("p", { lang: lang }, result.why)];
    if (result.confidence_sentence) why.push(h("p", { "class": "insight", lang: lang }, result.confidence_sentence));
    if (result.misconception) {
      why.push(h("p", { "class": "note" }, t("misconception.title") + ": " + (state.ui === "bn" ? result.misconception.name_bn : result.misconception.name)));
    }
    rows.push([t(understood ? "row.whyOk" : "row.whyGap"), why]);

    const insight = [h("p", null, insightFor(result))];
    const worked = workedBlock(sample);
    if (worked) insight.push(worked);
    rows.push([t("row.insight"), insight]);

    return h("dl", { "class": "rows" }, rows.map(function (row) {
      return h("div", { "class": "row" }, h("dt", null, row[0]), h("dd", null, row[1]));
    }));
  }

  function renderResult() {
    const result = state.result;
    const attempt = state.currentAttempt;
    const isLive = result.source === "live";
    const you = isLive;                                   // live results are the student's own; examples are about someone else
    const sample = attempt.source === "sample" ? sampleById(attempt.sampleId) : null;
    const concept = conceptById(attempt.conceptId);
    const overKey = !isLive ? null : (state.isRetest ? "result.over.retest" : "result.over.live");

    const pattern = strip([
      { label: t("pattern.familiar"), ok: result.recall_correct },
      { label: t("pattern.new"), ok: result.twist_correct },
      { label: t("pattern.confidence"), ok: null, text: I18N.num(result.confidence) + "/" + I18N.num(5) }]);

    return h("div", { "class": "flow" },
      progressBar(3),
      isLive ? null : provenanceRibbon(result, attempt),
      h("article", { "class": "result" + (isLive ? "" : " is-example") },
        h("p", { "class": "overline" }, conceptName(concept) + (overKey ? " · " + t(overKey) : "")),
        h("div", { "class": "verdict verdict-" + result.verdict },
          h("span", { "class": "verdict-icon", "aria-hidden": "true" }, VERDICT_ICON[result.verdict]),
          h("h1", { "class": "verdict-label", "data-autofocus": true, tabindex: "-1" }, verdictLabel(result.verdict))),
        h("p", { "class": "lead" }, t("headline." + result.verdict + (you ? ".you" : ".they"))),
        state.isRetest ? comparison() : pattern,
        resultRows(result, attempt, you, sample),
        h("div", { "class": "row" }, h("p", { "class": "row-label" }, t("row.next")), nextStep(result)),
        errorLine(),
        h("p", { "class": "note" }, t("why.note")),
        h("div", { "class": "disclosures" }, answersDisclosure(result, attempt), disagreeDisclosure(attempt))),
      state.isRetest ? null : h("div", { "class": "actions-row" },
        attempt.source === "sample" ? button(t("demo.tryOwn"), function () { beginSession(true); }, "text", { id: "try-own" }) : null,
        button(t("next.progress"), function () { go("progress"); }, "text", { id: "view-progress" }),
        button(t("next.concept"), function () { go("pick"); }, "text"))
    );
  }

  // ------------------------------------------------------------------ guided demo
  function demoSamples() {
    return state.demo.filter(function (s) { return s.concept_id === DEMO_CONCEPT_ID && s.twist_question_id === DEMO_TWIST_ID; });
  }

  function cap(text) { return text ? text.charAt(0).toUpperCase() + text.slice(1) : text; }

  /** Steps 1 and 2 of the demo: show what the sample student was asked, answered, and whether it was correct. */
  function renderTour() {
    const sample = sampleById(state.tourSampleId);
    const samples = demoSamples();
    const first = state.tourStep === 1;
    const question = questionById(first ? sample.recall_question_id : sample.twist_question_id);
    const answer = first ? sample.recall_answer : sample.twist_answer;
    const ok = first ? sample.result.recall_correct : sample.result.twist_correct;
    const lang = langAttr(sample.answer_language);

    const switcher = first && samples.length > 1
      ? h("div", { "class": "seg seg-fill", role: "group", "aria-label": t("tour.sample") }, samples.map(function (s) {
          return h("button", {
            type: "button", id: "tour-" + s.id, "class": "seg-btn", "aria-pressed": String(s.id === sample.id),
            onclick: function () { state.tourSampleId = s.id; state.pendingFocus = "tour-" + s.id; render(); }
          }, cap(sampleLabel(s)));
        }))
      : null;

    return h("div", { "class": "flow" },
      progressBar(state.tourStep),
      h("div", { "class": "ribbon", role: "note" }, t("tour.ribbon")),
      switcher,
      h("h1", { "class": "screen-title", id: "tour-title", "data-autofocus": true, tabindex: "-1" }, t(first ? "tour.recall.title" : "tour.twist.title")),
      h("section", { "class": "qa" },
        h("p", { "class": "overline" }, t("tour.asked")),
        h("p", { "class": "question", lang: lang }, questionText(question)),
        h("p", { "class": "overline" }, t("tour.answered")),
        h("blockquote", { "class": "quote answer-quote", lang: lang }, answer)),
      h("div", { "class": "mark-row" },
        h("span", { "class": "pill " + (ok ? "yes" : "no") }, h("span", { "aria-hidden": "true" }, ok ? "✓" : "✗"), h("b", null, t(ok ? "compare.correct" : "compare.notCorrect"))),
        h("p", null, t(first ? (ok ? "tour.recall.yes" : "tour.recall.no") : (ok ? "tour.twist.yes" : "tour.twist.no")))),
      first ? null : h("p", { "class": "note" }, t("tour.sure", { n: sample.confidence, label: t("confidence." + sample.confidence) })),
      h("div", { "class": "actions" },
        button(t(first ? "tour.next1" : "tour.next2"), function () {
          if (first) { state.tourStep = 2; state.pendingFocus = "tour-title"; window.scrollTo(0, 0); render(); }
          else loadSample(sample, false);
        }, "primary", { id: first ? "tour-next" : "tour-result", "class": "btn-lg btn-block-mobile" }),
        button(t("btn.back"), function () {
          if (first) go("home"); else { state.tourStep = 1; state.pendingFocus = "tour-title"; window.scrollTo(0, 0); render(); }
        }, "text"),
        first ? button(t("demo.tryOwn"), function () { beginSession(true); }, "text", { id: "try-own" }) : null)
    );
  }

  // ------------------------------------------------------------------ progress
  function summarize() {
    const own = state.attempts.filter(function (a) { return a.counts; });
    const initial = own.filter(function (a) { return a.kind === "initial"; });
    const n = initial.length;
    const recallK = initial.filter(function (a) { return a.recall_correct; }).length;
    const twistK = initial.filter(function (a) { return a.twist_correct; }).length;
    return {
      states: conceptStates(), n: n, recallK: recallK, twistK: twistK,
      gap: n ? Math.round(100 * (recallK - twistK) / n) : 0,
      overconfident: initial.filter(function (a) { return a.confidence >= 4 && !a.twist_correct; }).length,
      underconfident: initial.filter(function (a) { return a.confidence <= 2 && a.twist_correct; }).length
    };
  }

  /** What to practise next: gaps first, then maybe-memorized, then untested (lowest level first). */
  function suggestNext(states) {
    const depth = window.BujhiMap.levels(state.content.concepts).depth;
    function pick(kind) {
      const matches = state.content.concepts.filter(function (c) { return (states[c.id] || "untested") === kind; });
      matches.sort(function (a, b) { return depth[a.id] - depth[b.id]; });
      return matches[0] || null;
    }
    const order = ["foundation_gap", "memorized_maybe", "untested"];
    for (let i = 0; i < order.length; i++) {
      const concept = pick(order[i]);
      if (concept) return { concept: concept, kind: order[i] };
    }
    return null;
  }

  function summaryView(summary) {
    const groups = h("div", { "class": "groups" });
    ["understood", "memorized_maybe", "foundation_gap", "untested"].forEach(function (key) {
      const names = state.content.concepts.filter(function (c) { return (summary.states[c.id] || "untested") === key; }).map(conceptName);
      if (!names.length) return;
      groups.append(h("section", { "class": "state-" + key },
        h("h2", { "class": "group-title" }, h("span", { "class": "group-icon", "aria-hidden": "true" }, STATE_ICON[key]), t("state." + key)),
        h("p", { "class": "group-names" }, names.join(", "))));
    });

    const next = suggestNext(summary.states);
    const nextCard = h("section", { "class": "next-card" },
      h("h2", null, t("progress.next")),
      next ? h("p", null, conceptName(next.concept) + ". " + t("progress.next." + next.kind)) : h("p", null, t("progress.next.done")),
      next ? button(t("progress.practise", { name: conceptName(next.concept) }), function () { practiseConcept(next.concept.id); }, "primary", { id: "practise-next", "class": "btn-block-mobile" }) : null);

    const details = [];
    if (summary.n > 0) {
      const signed = summary.gap > 0 ? "+" + summary.gap : String(summary.gap);
      details.push(
        h("p", null, t("details.familiar", { k: summary.recallK, n: summary.n })),
        h("p", null, t("details.new", { k: summary.twistK, n: summary.n })),
        h("p", null, h("strong", null, t("details.gap", { value: signed })), " ", t(summary.gap > 0 ? "details.gapPos" : summary.gap === 0 ? "details.gapZero" : "details.gapNeg")));
      if (summary.overconfident) details.push(h("p", null, t("conf.over", { k: summary.overconfident, n: summary.n })));
      if (summary.underconfident) details.push(h("p", null, t("conf.under", { k: summary.underconfident, n: summary.n })));
      if (!summary.overconfident && !summary.underconfident) details.push(h("p", null, t("conf.aligned")));
      details.push(h("p", { "class": "note" }, t("details.firstOnly") + " " + t("details.limit")));
    }

    const history = h("ul", { "class": "history" }, state.attempts.map(function (a) {
      const tags = [t(a.kind === "retest" ? "history.retest" : "history.initial")];
      if (a.source === "sample") tags.push(t("history.sample"));
      if (a.source === "fallback") tags.push(t("history.fallback"));
      if (a.disagree) tags.push(t("history.disagreed"));
      return h("li", null, conceptName(conceptById(a.conceptId)) + " — " + verdictLabel(a.verdict) + " (" + tags.join("; ") + ")");
    }));

    return h("div", { "class": "flow" },
      groups, nextCard,
      h("div", { "class": "disclosures" },
        details.length ? disclosure("details", t("details.title"), details) : null,
        disclosure("history", t("history.title"), history)));
  }

  function renderProgress() {
    const root = h("div", { "class": "flow" });
    root.append(h("h1", { "class": "screen-title", "data-autofocus": true, tabindex: "-1" }, t("progress.title")));

    if (!state.attempts.length) {
      root.append(h("p", null, t("progress.empty")), button(t("progress.home"), function () { go("home"); }, "primary"));
      return root;
    }
    if (state.attempts.some(function (a) { return a.source === "sample"; })) root.append(h("p", { "class": "note" }, t("progress.demoNote")));

    const tabs = h("div", { "class": "seg", role: "group", "aria-label": t("progress.title") });
    [["summary", "progress.tab.summary"], ["map", "progress.tab.map"]].forEach(function (pair) {
      tabs.append(h("button", {
        type: "button", id: "tab-" + pair[0], "class": "seg-btn", "aria-pressed": String(state.progressTab === pair[0]),
        onclick: function () { state.progressTab = pair[0]; state.pendingFocus = "tab-" + pair[0]; render(); }
      }, t(pair[1])));
    });
    root.append(h("div", null, tabs));

    const summary = summarize();
    if (state.progressTab === "map") {
      root.append(h("div", { "class": "flow" },
        h("p", { "class": "note" }, t("map.help")),
        window.BujhiMap.render(state.content.concepts, summary.states, { ui: state.ui, t: t, onPractise: practiseConcept })));
    } else {
      root.append(summaryView(summary));
    }

    root.append(h("div", { "class": "actions-row" },
      button(t("progress.home"), function () { go("home"); }, "text"),
      button(t("progress.clear"), function () { state.attempts = []; state.seenTwistIds = []; state.open = {}; render(); }, "text")));
    return root;
  }

  function renderFatal() {
    return h("section", { "class": "flow" },
      h("h1", { "class": "screen-title", "data-autofocus": true, tabindex: "-1" }, t("fatal.title")),
      h("p", { "class": "error", role: "alert" }, state.fatal));
  }

  // --------------------------------------------------------------------- flow
  function render() {
    I18N.setLanguage(state.ui);
    renderShell();

    let node;
    if (state.fatal) node = renderFatal();
    else if (!state.content) node = h("p", { "class": "muted" }, t("loading"));
    else {
      const screens = { home: renderHome, pick: renderPick, recall: renderRecall, tour: renderTour, twist: renderTwist, result: renderResult, retest: renderRetest, progress: renderProgress };
      node = screens[state.screen]();
    }
    appRoot.replaceChildren(node);

    if (lastScreen !== null && lastScreen !== state.screen) {
      window.scrollTo(0, 0);
      const heading = appRoot.querySelector("[data-autofocus]");
      if (heading) heading.focus({ preventScroll: true });
    }
    lastScreen = state.screen;

    if (state.pendingFocus) {
      const target = document.getElementById(state.pendingFocus);
      state.pendingFocus = null;
      if (target) target.focus();
    }
  }

  function go(screen) {
    state.screen = screen;
    state.error = null;
    render();
  }

  function beginSession(demo) {
    const conceptId = demo ? DEMO_CONCEPT_ID : state.conceptId;
    const recall = questionsFor(conceptId, "recall")[0];
    const twists = questionsFor(conceptId, "twist");
    let twist = twists.find(function (q) { return state.seenTwistIds.indexOf(q.id) === -1; }) || twists[0];
    if (demo) twist = twists.find(function (q) { return q.id === DEMO_TWIST_ID; }) || twist;

    Object.assign(state, {
      demoMode: demo,
      conceptId: conceptId,
      recallQuestionId: recall.id,
      twistQuestionId: twist.id,
      recallAnswer: "", twistAnswer: "", confidence: 3, confidenceTouched: false,
      retestId: null, retestAnswer: "", retestConfidence: 3, retestTouched: false,
      sampleId: null, result: null, currentAttempt: null, initialAttempt: null, isRetest: false,
      hints: null, hintIndex: 0, hintsLoading: false, hintNotice: null, hintSource: null,
      busy: false, error: null, screen: "recall"
    });
    RESULT_DISCLOSURES.forEach(function (key) { delete state.open[key]; });
    render();
  }

  function startJudgeDemo() {
    state.ui = "en";
    state.answerLang = "en";
    const samples = demoSamples();
    if (!samples.length) { beginSession(true); return; }   // no saved samples on this server: plain live flow
    state.demoMode = true;
    state.tourSampleId = samples[0].id;
    state.tourStep = 1;
    go("tour");
  }

  function practiseConcept(conceptId) {
    state.conceptId = conceptId;
    beginSession(false);
  }

  function submitRecall() {
    const problem = validateAnswer(state.recallAnswer);
    if (problem) { state.error = problem; state.pendingFocus = "recall-answer"; render(); return; }
    go("twist");
  }

  function recordResult(result, retest, sampleId) {
    const source = result.source === "live" ? "live" : (sampleId ? "sample" : "fallback");
    const attempt = {
      conceptId: state.conceptId,
      twistId: retest ? state.retestId : state.twistQuestionId,
      kind: retest ? "retest" : "initial",
      recall_correct: result.recall_correct,
      twist_correct: result.twist_correct,
      verdict: result.verdict,
      confidence: result.confidence,
      source: source,
      sampleId: sampleId || null,
      counts: source !== "fallback",   // a saved example shown after a live failure is not the student's result
      disagree: false
    };
    state.attempts.push(attempt);
    state.currentAttempt = attempt;
    if (!retest) {
      state.initialAttempt = attempt;
      state.hints = null; state.hintIndex = 0; state.retestId = null; state.hintNotice = null; state.hintSource = null;
    }
    if (state.seenTwistIds.indexOf(attempt.twistId) === -1) state.seenTwistIds.push(attempt.twistId);
    RESULT_DISCLOSURES.forEach(function (key) { delete state.open[key]; });
    state.result = result;
    state.isRetest = retest;
    state.error = null;
    state.screen = "result";
    announce(t("result.announce", { verdict: verdictLabel(result.verdict) }));
  }

  async function submitDiagnosis(retest) {
    const answer = retest ? state.retestAnswer : state.twistAnswer;
    const touched = retest ? state.retestTouched : state.confidenceTouched;

    let problem = validateAnswer(answer) || validateAnswer(state.recallAnswer);
    if (!problem && !touched) problem = t("confidence.required");
    if (problem) { state.error = problem; state.pendingFocus = "form-error"; render(); return; }

    state.sampleId = null;           // these are the student's own words: use live AI
    state.busy = true;
    state.error = null;
    render();
    try {
      const result = await api("/api/diagnose", {
        concept_id: state.conceptId,
        recall_question_id: state.recallQuestionId,
        twist_question_id: retest ? state.retestId : state.twistQuestionId,
        recall_answer: state.recallAnswer.trim(),
        twist_answer: answer.trim(),
        confidence: retest ? state.retestConfidence : state.confidence,
        language: state.answerLang
      });
      recordResult(result, retest, null);
    } catch (error) {
      state.error = error.message;
      state.pendingFocus = "form-error";
      announce(error.message);
    }
    await refreshUsage();
    state.busy = false;
    render();
  }

  function loadSample(sample, retest) {
    state.conceptId = sample.concept_id;
    state.answerLang = sample.answer_language;
    state.recallQuestionId = sample.recall_question_id;
    state.recallAnswer = sample.recall_answer;
    state.sampleId = sample.id;
    if (retest) {
      state.retestAnswer = sample.twist_answer;
      state.retestConfidence = sample.confidence;
      state.retestTouched = true;
    } else {
      state.twistQuestionId = sample.twist_question_id;
      state.twistAnswer = sample.twist_answer;
      state.confidence = sample.confidence;
      state.confidenceTouched = true;
    }
    recordResult(sample.result, retest, sample.id);
    render();
  }

  function realMisconceptionId() {
    const id = state.result && state.result.misconception_id;
    return id && NOT_A_REAL_MISCONCEPTION.indexOf(id) === -1 ? id : null;
  }

  async function requestHints() {
    if (state.sampleId) {
      const sample = sampleById(state.sampleId);
      if (sample) {
        state.hints = sample.hints.slice();
        state.hintIndex = 0;
        state.retestId = sample.retest_question_id;
        state.hintSource = "sample";
        state.hintNotice = null;
        state.pendingFocus = "hint-label";
        render();
        return;
      }
    }
    state.hintsLoading = true;
    state.error = null;
    render();
    try {
      const response = await api("/api/hint", {
        concept_id: state.conceptId,
        twist_question_id: state.twistQuestionId,
        twist_answer: state.twistAnswer.trim(),
        language: state.answerLang,
        misconception_id: realMisconceptionId(),
        seen_twist_ids: state.seenTwistIds
      });
      state.hints = response.hints;
      state.hintIndex = 0;
      state.retestId = response.retest_question_id;
      state.hintSource = response.source;
      state.hintNotice = response.notice || null;
      state.pendingFocus = "hint-label";
    } catch (error) {
      state.error = error.message;
      announce(error.message);
    }
    await refreshUsage();
    state.hintsLoading = false;
    render();
  }

  function nextHint() {
    if (state.hints && state.hintIndex < state.hints.length - 1) {
      state.hintIndex += 1;
      state.pendingFocus = "hint-label";
      announce(t("hints.label", { n: state.hintIndex + 1, total: state.hints.length }));
      render();
    }
  }

  function prevHint() {
    if (state.hintIndex > 0) {
      state.hintIndex -= 1;
      state.pendingFocus = "hint-label";
      render();
    }
  }

  /** Start a different twist question on the same concept (after hints, or straight after a correct answer). */
  function startRetest() {
    const id = state.retestId || nextTwistId(state.conceptId);
    if (!id) { state.error = t("retest.none"); render(); return; }
    state.retestId = id;
    state.retestAnswer = "";
    state.retestConfidence = 3;
    state.retestTouched = false;
    go("retest");
  }

  // --------------------------------------------------------------------- init
  async function init() {
    document.getElementById("logo-home").addEventListener("click", function () { go("home"); });
    render();
    try {
      state.content = await api("/api/content");
      state.conceptId = state.content.concepts[0].id;
    } catch (error) {
      state.fatal = error.message;
      render();
      return;
    }
    try {
      state.demo = (await api("/api/demo")).samples || [];
    } catch (ignore) {
      state.demo = [];   // the live flow still works without saved examples
    }
    await refreshUsage();
    render();
  }

  init();
})();