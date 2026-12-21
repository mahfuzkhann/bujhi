/* Bujhi front end (plain JavaScript, no frameworks, no storage).
 *
 * All session state lives in the `state` object below, i.e. in browser memory only.
 * Refreshing or closing the tab resets it. Nothing is written to localStorage,
 * sessionStorage or cookies.
 *
 * The verdict and the confidence sentence come from the BACKEND (Python code);
 * this file only displays them.
 */
(function () {
  "use strict";

  const I18N = window.BujhiI18n;
  const t = I18N.t;

  // The judge demo is fixed by the project brief: concept C5, twist question T5a.
  const DEMO_CONCEPT_ID = "C5";
  const DEMO_TWIST_ID = "T5a";
  const VERDICT_ICON = { understood: "✓", memorized_maybe: "?", foundation_gap: "!" };
  const NOT_A_REAL_MISCONCEPTION = ["none", "other"];
  const REQUEST_TIMEOUT_MS = 60000;

  const state = {
    content: null,
    demo: [],
    fatal: null,
    usage: null,           // { limit, used, remaining } of the server-wide live-AI budget

    ui: "en",              // interface language: en | bn
    answerLang: "en",      // answer language: en | bn | banglish
    screen: "start",       // start | recall | twist | result | retest | summary
    demoMode: false,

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
    hintsShown: 0,
    hintsLoading: false,
    hintNotice: null,
    hintSource: null,

    attempts: [],          // every result shown this session
    seenTwistIds: [],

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

  // ------------------------------------------------------------------- shell
  function langToggle() {
    const group = h("div", { "class": "seg", role: "group", "aria-label": t("ui.label") });
    [["en", "EN"], ["bn", "বাংলা"]].forEach(function (pair) {
      const code = pair[0];
      group.append(h("button", {
        type: "button",
        id: "ui-lang-" + code,
        "class": "seg-btn" + (state.ui === code ? " is-active" : ""),
        "aria-pressed": String(state.ui === code),
        lang: langAttr(code),
        onclick: function () { state.ui = code; state.pendingFocus = "ui-lang-" + code; render(); }
      }, pair[1]));
    });
    return group;
  }

  function renderShell() {
    document.getElementById("tagline").textContent = t("tagline");
    const slot = document.getElementById("header-lang");
    slot.replaceChildren();
    if (state.screen !== "start") slot.append(langToggle());
    document.getElementById("site-footer").replaceChildren(
      h("p", null, t("footer.note")),
      h("p", null, t("footer.bn"))
    );
  }

  function stepper(current) {
    const names = ["recall", "twist", "result"];
    const label = t("step.label", { n: current, name: t("step." + names[current - 1]) });
    return h("ol", { "class": "stepper", "aria-label": label },
      names.map(function (name, i) {
        const n = i + 1;
        return h("li", {
          "class": n < current ? "is-done" : n === current ? "is-current" : "",
          "aria-current": n === current ? "step" : false
        }, n + ". " + t("step." + name));
      })
    );
  }

  /** One line telling the student how many live AI answers the demo still has. */
  function usageNote() {
    const usage = state.usage;
    if (!usage) return null;
    return h("p", { "class": "note", id: "usage-note" },
      usage.remaining > 0 ? t("usage.left", { remaining: usage.remaining, limit: usage.limit }) : t("usage.none"));
  }

  async function refreshUsage() {
    try { state.usage = await api("/api/usage"); } catch (ignore) { /* the note simply stays as it was */ }
  }

  function errorLine() {
    return state.error ? h("p", { "class": "error", role: "alert", id: "form-error", tabindex: "-1" }, state.error) : null;
  }

  // ------------------------------------------------------------------ screens
  function renderStart() {
    const content = state.content;

    const conceptSelect = h("select", {
      id: "concept-select",
      onchange: function (event) { state.conceptId = event.target.value; }
    }, content.concepts.map(function (c) { return h("option", { value: c.id }, conceptName(c)); }));
    conceptSelect.value = state.conceptId;

    const langRadios = ["en", "bn", "banglish"].map(function (code) {
      return h("label", { "class": "radio" },
        h("input", {
          type: "radio", name: "answer-lang", value: code, checked: state.answerLang === code,
          onchange: function () { state.answerLang = code; }
        }),
        h("span", null, t("answerLang." + code))
      );
    });

    return h("div", { "class": "stack" },
      h("div", { "class": "demo-hero" },
        h("button", { type: "button", id: "judge-demo", "class": "btn btn-primary btn-large", onclick: startJudgeDemo }, t("demo.button")),
        h("p", { "class": "muted" }, t("demo.sub"))
      ),
      h("section", { "class": "card" },
        h("h1", { "class": "screen-title", tabindex: "-1" }, t("start.heading")),
        h("p", null, t("start.problem")),
        h("h2", { "class": "small-title" }, t("how.title")),
        h("ol", { "class": "how-list" }, h("li", null, t("how.1")), h("li", null, t("how.2")), h("li", null, t("how.3"))),
        h("p", { "class": "note" }, t("how.caution"))
      ),
      h("section", { "class": "card" },
        h("div", { "class": "field" }, h("label", { "for": "concept-select" }, t("concept.label")), conceptSelect),
        h("fieldset", { "class": "field" },
          h("legend", null, t("answerLang.label")),
          h("div", { "class": "radio-group" }, langRadios),
          h("p", { "class": "note", style: "margin-top:.5rem" }, t("answerLang.banglishNote")),
          h("p", { "class": "note" }, t("answerLang.separate"))
        ),
        h("fieldset", { "class": "field" }, h("legend", null, t("ui.label")), langToggle()),
        h("button", { type: "button", id: "start-btn", "class": "btn btn-primary btn-large", onclick: function () { beginSession(false); } }, t("start.button")),
        h("p", { "class": "note", style: "margin-top:.8rem" }, t("privacy")),
        usageNote(),
        state.attempts.length
          ? h("button", { type: "button", "class": "btn btn-quiet", onclick: function () { go("summary"); } }, t("summary.open"))
          : null
      )
    );
  }

  function answerField(id, value, onInput) {
    const max = state.content.max_answer_chars;
    const counter = h("span", { "class": "counter", id: id + "-count" }, t("answer.count", { n: value.length, max: max }));
    const area = h("textarea", {
      id: id, rows: "6", maxlength: String(max), lang: langAttr(state.answerLang),
      "aria-describedby": id + "-count", value: value
    });
    area.addEventListener("input", function () {
      onInput(area.value);
      counter.textContent = t("answer.count", { n: area.value.length, max: max });
    });
    return h("div", { "class": "field" }, h("label", { "for": id }, t("answer.label")), area, counter);
  }

  function questionBlock(question) {
    const concept = conceptById(question.concept_id);
    return [
      h("span", { "class": "chip" }, t("concept.chip", { name: conceptName(concept) })),
      h("p", { "class": "question", lang: langAttr(state.answerLang) }, questionText(question))
    ];
  }

  function validateAnswer(text) {
    const trimmed = text.trim();
    if (!trimmed) return t("answer.empty");
    if (trimmed.length > state.content.max_answer_chars) return t("answer.tooLong", { max: state.content.max_answer_chars });
    return null;
  }

  function renderDemoBar() {
    const samples = state.demo.filter(function (s) { return s.concept_id === DEMO_CONCEPT_ID && s.twist_question_id === DEMO_TWIST_ID; });
    return h("section", { "class": "demo-bar" },
      h("h2", null, t("demo.bar.title")),
      h("p", null, samples.length ? t("demo.bar.body") : t("demo.unavailable")),
      samples.length
        ? h("div", { "class": "btn-row", style: "margin-top:0" }, samples.map(function (sample) {
            return h("button", { type: "button", "class": "btn", id: "sample-" + sample.id, onclick: function () { loadSample(sample, false); } },
              t("demo.sample.btn", { label: sampleLabel(sample) }));
          }))
        : null
    );
  }

  function renderRecall() {
    const question = questionById(state.recallQuestionId);
    return h("div", { "class": "stack" },
      stepper(1),
      state.demoMode ? renderDemoBar() : null,
      h("section", { "class": "card" },
        h("h2", { "class": "screen-title", tabindex: "-1" }, t("recall.heading")),
        questionBlock(question),
        h("p", { "class": "note" }, t("recall.help")),
        answerField("recall-answer", state.recallAnswer, function (v) { state.recallAnswer = v; state.sampleId = null; }),
        errorLine(),
        h("div", { "class": "btn-row" },
          h("button", { type: "button", "class": "btn btn-quiet", onclick: function () { go("start"); } }, t("btn.back")),
          h("button", { type: "button", id: "recall-continue", "class": "btn btn-primary", onclick: submitRecall }, t("btn.continue"))
        )
      )
    );
  }

  function confidenceControl(kind) {
    const valueKey = kind === "retest" ? "retestConfidence" : "confidence";
    const touchedKey = kind === "retest" ? "retestTouched" : "confidenceTouched";
    const id = "confidence-" + kind;
    const readout = h("output", { id: id + "-out", "class": "conf-readout", "for": id, "aria-live": "polite" });
    const input = h("input", {
      type: "range", id: id, min: "1", max: "5", step: "1", value: String(state[valueKey]),
      "aria-describedby": id + "-help", disabled: state.busy
    });
    function update() {
      const v = Number(input.value);
      const touched = state[touchedKey];
      readout.textContent = touched ? v + "/5 · " + t("confidence." + v) : t("confidence.unset");
      input.setAttribute("aria-valuetext", touched ? v + " / 5, " + t("confidence." + v) : t("confidence.unset"));
    }
    function touch() { state[valueKey] = Number(input.value); state[touchedKey] = true; update(); }
    input.addEventListener("input", touch);
    input.addEventListener("change", touch);
    input.addEventListener("pointerdown", touch);
    update();

    return h("div", { "class": "conf-box" },
      h("h3", { id: id + "-label" }, t("confidence.label")),
      h("p", { "class": "note", id: id + "-help" }, t("confidence.help")),
      input,
      h("div", { "class": "conf-scale", "aria-hidden": "true" }, [1, 2, 3, 4, 5].map(function (n) { return h("span", null, String(n)); })),
      h("div", { "class": "conf-ends", "aria-hidden": "true" }, h("span", null, "1 = " + t("confidence.1")), h("span", null, "5 = " + t("confidence.5"))),
      readout
    );
  }

  function renderTwist() {
    const question = questionById(state.twistQuestionId);
    return h("div", { "class": "stack" },
      stepper(2),
      h("section", { "class": "card" },
        h("h2", { "class": "screen-title", tabindex: "-1" }, t("twist.heading")),
        questionBlock(question),
        h("p", { "class": "note" }, t("twist.help")),
        answerField("twist-answer", state.twistAnswer, function (v) { state.twistAnswer = v; state.sampleId = null; }),
        confidenceControl("main"),
        usageNote(),
        errorLine(),
        state.busy ? h("p", { "class": "muted", role: "status" }, t("status.judging")) : null,
        h("div", { "class": "btn-row" },
          h("button", { type: "button", "class": "btn btn-quiet", disabled: state.busy, onclick: function () { go("recall"); } }, t("btn.back")),
          h("button", { type: "button", id: "get-result", "class": "btn btn-primary", disabled: state.busy, onclick: function () { submitDiagnosis(false); } }, t("btn.diagnose"))
        )
      )
    );
  }

  function renderRetest() {
    const question = questionById(state.retestId);
    const savedRetest = state.sampleId
      ? state.demo.find(function (s) { return s.concept_id === state.conceptId && s.twist_question_id === state.retestId; })
      : null;
    return h("div", { "class": "stack" },
      stepper(2),
      h("section", { "class": "card" },
        h("h2", { "class": "screen-title", tabindex: "-1" }, t("retest.heading")),
        questionBlock(question),
        h("p", { "class": "note" }, t("retest.help")),
        savedRetest
          ? h("p", null, h("button", { type: "button", id: "load-retest-sample", "class": "btn", onclick: function () { loadSample(savedRetest, true); } }, t("retest.loadSample")))
          : null,
        answerField("retest-answer", state.retestAnswer, function (v) { state.retestAnswer = v; state.sampleId = null; }),
        confidenceControl("retest"),
        errorLine(),
        state.busy ? h("p", { "class": "muted", role: "status" }, t("status.judging")) : null,
        h("div", { "class": "btn-row" },
          h("button", { type: "button", "class": "btn btn-quiet", disabled: state.busy, onclick: function () { go("result"); } }, t("btn.back")),
          h("button", { type: "button", id: "get-retest-result", "class": "btn btn-primary", disabled: state.busy, onclick: function () { submitDiagnosis(true); } }, t("btn.diagnose"))
        )
      )
    );
  }

  function sourceBanner(result, attempt) {
    if (result.source === "live") {
      return h("p", { "class": "chip" }, t("badge.live"));
    }
    if (attempt.source === "sample") {
      const sample = sampleById(attempt.sampleId);
      return h("div", { "class": "banner banner-info" },
        h("strong", null, t("sample.title")),
        t("sample.note", { label: sample ? sampleLabel(sample) : "" })
      );
    }
    // Live AI failed and the server sent a saved example instead.
    const example = result.example;
    return h("div", { "class": "banner banner-warn", role: "alert" },
      h("strong", null, result.notice || ""),
      state.ui === "bn" ? h("span", { lang: "bn" }, t(result.fallback_reason === "limit_reached" ? "fallback.limit.bn" : "fallback.bn")) : null,
      example
        ? h("div", { "class": "example-box" },
            h("strong", null, t("fallback.exampleTitle")),
            h("span", null, t("fallback.exampleBody")),
            h("em", { lang: langAttr(example.answer_language) }, "“" + example.twist_answer + "”"))
        : null
    );
  }

  function verdictBadge(verdict) {
    return h("div", { "class": "verdict verdict-" + verdict },
      h("span", { "class": "verdict-icon", "aria-hidden": "true" }, VERDICT_ICON[verdict]),
      h("div", null,
        h("p", { "class": "verdict-label" }, verdictLabel(verdict)),
        h("p", { "class": "verdict-desc" }, t("verdict." + verdict + ".desc"))
      )
    );
  }

  function comparisonCard() {
    const first = state.initialAttempt;
    const second = state.currentAttempt;
    if (!first || !second || !second.counts) return null;
    function judged(ok) {
      return h("span", { "class": "tag " + (ok ? "tag-yes" : "tag-no") }, (ok ? "✓ " : "✗ ") + t(ok ? "compare.correct" : "compare.notCorrect"));
    }
    const messageKey = first.twist_correct
      ? (second.twist_correct ? "compare.stayCorrect" : "compare.worse")
      : (second.twist_correct ? "compare.improved" : "compare.stayWrong");
    return h("section", { "class": "card" },
      h("h3", null, t("compare.title")),
      h("table", { "class": "compare" },
        h("tbody", null,
          h("tr", null, h("th", { scope: "row" }, t("compare.recall")), h("td", null, judged(first.recall_correct))),
          h("tr", null, h("th", { scope: "row" }, t("compare.twist1")), h("td", null, judged(first.twist_correct))),
          h("tr", null, h("th", { scope: "row" }, t("compare.twist2")), h("td", null, judged(second.twist_correct)))
        )
      ),
      h("p", null, t(messageKey))
    );
  }

  function hintsBlock() {
    if (state.hintsLoading) return h("div", { "class": "hints", role: "status" }, h("p", { "class": "muted" }, t("hints.loading")));
    if (!state.hints) return null;
    const total = state.hints.length;
    const shown = state.hints.slice(0, state.hintsShown);
    const hintLang = state.result.example ? state.result.example.answer_language : state.answerLang;
    const allShown = state.hintsShown >= total;

    return h("div", { "class": "hints", id: "hints" },
      state.hintSource !== "live" ? h("p", { "class": "note" }, state.hintNotice || t("hints.noteSaved")) : null,
      shown.map(function (text, i) {
        return h("div", { "class": "hint" },
          h("p", { "class": "hint-label", id: "hint-" + (i + 1), tabindex: "-1" }, t("hints.title", { n: i + 1, total: total })),
          h("p", { lang: langAttr(hintLang), style: "margin:0" }, text)
        );
      }),
      allShown
        ? h("div", null,
            h("p", { "class": "note" }, t("hints.done")),
            state.retestId
              ? h("button", { type: "button", id: "start-retest", "class": "btn btn-primary", onclick: startRetest }, t("retest.button"))
              : h("p", { "class": "note" }, t("retest.none")))
        : h("button", { type: "button", id: "next-hint", "class": "btn", onclick: nextHint }, t("hints.next"))
    );
  }

  function renderResult() {
    const result = state.result;
    const attempt = state.currentAttempt;
    const isLive = result.source === "live";
    const textLang = langAttr(result.example ? result.example.answer_language : state.answerLang);

    const resultCard = h("section", { "class": "card result-card", "aria-live": "polite" },
      h("h2", { "class": "screen-title", tabindex: "-1" }, state.isRetest ? t("result.retestHeading") : t("result.heading")),
      sourceBanner(result, attempt),
      verdictBadge(result.verdict),
      h("div", { "class": "why-box" },
        h("h3", null, t("why.title")),
        h("p", { lang: textLang }, result.why),
        result.confidence_sentence ? h("p", { "class": "conf-sentence", lang: textLang }, result.confidence_sentence) : null
      ),
      result.misconception
        ? h("p", null, h("strong", null, t("misconception.title") + ": "), state.ui === "bn" ? result.misconception.name_bn : result.misconception.name)
        : null,
      result.evidence
        ? h("div", null,
            h("p", { "class": "section-label" }, h("strong", null, isLive ? t("evidence.title") : t("evidence.titleSample"))),
            h("blockquote", { "class": "evidence", lang: textLang }, "“" + result.evidence + "”"))
        : null,
      h("h3", { "class": "section-label" }, t("feedback.title")),
      h("p", { lang: textLang }, result.explanation),
      h("p", { "class": "note" }, t("result.limits")),
      renderDisagree(attempt),
      h("div", { "class": "btn-row" },
        (!state.isRetest && !state.hints && !state.hintsLoading)
          ? h("button", { type: "button", id: "show-hints", "class": "btn btn-primary", onclick: requestHints }, t("hints.button"))
          : null,
        h("button", { type: "button", "class": "btn", id: "view-summary", onclick: function () { go("summary"); } }, t("nav.summary")),
        h("button", { type: "button", "class": "btn btn-quiet", onclick: function () { go("start"); } }, t("nav.newConcept"))
      ),
      state.error ? errorLine() : null,
      state.isRetest ? null : hintsBlock()
    );

    return h("div", { "class": "stack" }, stepper(3), resultCard, state.isRetest ? comparisonCard() : null);
  }

  function renderDisagree(attempt) {
    if (attempt.source === "fallback") return null; // not the student's own result, nothing to disagree with
    if (attempt.disagree) {
      return h("div", { "class": "banner banner-info", role: "status" },
        h("span", null, t("disagree.recorded")), " ",
        h("button", { type: "button", "class": "btn btn-quiet", onclick: function () { attempt.disagree = false; render(); } }, t("disagree.undo"))
      );
    }
    return h("p", null, h("button", {
      type: "button", id: "disagree", "class": "btn btn-quiet",
      onclick: function () { attempt.disagree = true; state.pendingFocus = "disagree-note"; render(); }
    }, t("disagree.button")));
  }

  // ----------------------------------------------------------------- summary
  function summarize() {
    const own = state.attempts.filter(function (a) { return a.counts; });
    const initial = own.filter(function (a) { return a.kind === "initial"; });
    const states = {};
    own.forEach(function (a) { states[a.conceptId] = a.verdict; }); // latest result per concept wins
    const n = initial.length;
    const recallK = initial.filter(function (a) { return a.recall_correct; }).length;
    const twistK = initial.filter(function (a) { return a.twist_correct; }).length;
    return {
      states: states,
      n: n,
      recallK: recallK,
      twistK: twistK,
      recallPct: n ? Math.round(100 * recallK / n) : 0,
      twistPct: n ? Math.round(100 * twistK / n) : 0,
      gap: n ? Math.round(100 * (recallK - twistK) / n) : 0,
      overconfident: initial.filter(function (a) { return a.confidence >= 4 && !a.twist_correct; }).length,
      underconfident: initial.filter(function (a) { return a.confidence <= 2 && a.twist_correct; }).length
    };
  }

  function renderSummary() {
    const summary = summarize();
    const concepts = state.content.concepts;
    const wrap = h("div", { "class": "stack" });

    const head = h("section", { "class": "card" },
      h("h2", { "class": "screen-title", tabindex: "-1" }, t("summary.heading")),
      state.attempts.length === 0 ? h("p", null, t("summary.empty")) : null
    );
    wrap.append(head);

    if (state.attempts.length > 0) {
      const mapSvg = window.BujhiMap.render(concepts, summary.states, {
        ui: state.ui,
        title: t("map.title"),
        description: t("map.sr", { n: concepts.length }),
        label: function (key) { return t("state." + key); }
      });
      const legendKeys = ["understood", "memorized_maybe", "foundation_gap", "untested"];

      wrap.append(h("section", { "class": "card" },
        h("h3", null, t("map.title")),
        h("p", { "class": "note" }, t("map.help")),
        h("div", { "class": "map-scroll", role: "region", tabindex: "0", "aria-label": t("map.title") }, mapSvg),
        h("h3", { "class": "small-title" }, t("legend.title")),
        h("ul", { "class": "legend" }, legendKeys.map(function (key) {
          return h("li", null, h("span", { "class": "swatch node-" + key, "aria-hidden": "true" }, window.BujhiMap.icons[key]), t("state." + key));
        })),
        h("h3", { "class": "small-title" }, t("results.list.title")),
        h("ul", { "class": "plain-list" }, concepts.map(function (c) {
          const key = summary.states[c.id] || "untested";
          return h("li", null, conceptName(c) + ": ", h("strong", null, window.BujhiMap.icons[key] + " " + t("state." + key)));
        }))
      ));

      let gapText;
      let gapDetail = null;
      if (summary.n === 0) {
        gapText = h("p", null, t("gap.none"));
      } else {
        const signed = summary.gap > 0 ? "+" + summary.gap : String(summary.gap);
        gapText = h("div", null,
          h("p", { "class": "big-number" }, t("gap.value", { value: signed })),
          h("p", null, t("gap.recall", { pct: summary.recallPct, k: summary.recallK, n: summary.n })),
          h("p", null, t("gap.twist", { pct: summary.twistPct, k: summary.twistK, n: summary.n }))
        );
        gapDetail = h("p", null, t(summary.gap > 0 ? "gap.pos" : summary.gap === 0 ? "gap.zero" : "gap.neg"));
      }
      wrap.append(h("section", { "class": "card" },
        h("h3", null, t("gap.title")), gapText, gapDetail,
        h("p", { "class": "note" }, t("gap.firstOnly")),
        h("p", { "class": "note" }, t("gap.limit"))
      ));

      const confLines = [];
      if (summary.n === 0) confLines.push(h("p", null, t("conf.none")));
      else {
        if (summary.overconfident) confLines.push(h("p", null, t("conf.over", { k: summary.overconfident, n: summary.n })));
        if (summary.underconfident) confLines.push(h("p", null, t("conf.under", { k: summary.underconfident, n: summary.n })));
        if (!summary.overconfident && !summary.underconfident) confLines.push(h("p", null, t("conf.aligned")));
      }
      wrap.append(h("section", { "class": "card" },
        h("h3", null, t("conf.title")), confLines, h("p", { "class": "note" }, t("gap.limit"))));

      wrap.append(h("section", { "class": "card" },
        h("h3", null, t("log.title")),
        h("ul", { "class": "plain-list" }, state.attempts.map(function (a) {
          const tags = [t(a.kind === "retest" ? "log.retest" : "log.initial")];
          if (a.source === "sample") tags.push(t("log.sample"));
          if (a.source === "fallback") tags.push(t("log.fallback"));
          if (a.disagree) tags.push(t("log.disagreed"));
          return h("li", null, conceptName(conceptById(a.conceptId)) + " — " + verdictLabel(a.verdict) + " (" + tags.join("; ") + ")");
        })),
        state.attempts.some(function (a) { return a.source === "sample"; }) ? h("p", { "class": "note" }, t("summary.includesSamples")) : null
      ));
    }

    wrap.append(h("div", { "class": "btn-row" },
      h("button", { type: "button", "class": "btn btn-primary", onclick: function () { go("start"); } }, t("nav.start")),
      state.attempts.length
        ? h("button", { type: "button", "class": "btn btn-quiet", onclick: function () { state.attempts = []; state.seenTwistIds = []; render(); } }, t("summary.clear"))
        : null
    ));
    return wrap;
  }

  function renderFatal() {
    return h("section", { "class": "card" },
      h("h1", { "class": "screen-title", tabindex: "-1" }, t("fatal.title")),
      h("p", { "class": "error", role: "alert" }, state.fatal)
    );
  }

  // --------------------------------------------------------------------- flow
  function render() {
    I18N.setLanguage(state.ui);
    renderShell();

    let node;
    if (state.fatal) node = renderFatal();
    else if (!state.content) node = h("p", { "class": "muted" }, t("loading"));
    else {
      const screens = { start: renderStart, recall: renderRecall, twist: renderTwist, result: renderResult, retest: renderRetest, summary: renderSummary };
      node = screens[state.screen]();
    }
    appRoot.replaceChildren(node);

    const screenChanged = lastScreen !== null && lastScreen !== state.screen;
    if (screenChanged) {
      window.scrollTo(0, 0);
      const heading = appRoot.querySelector("h1, h2.screen-title");
      if (heading) heading.focus({ preventScroll: true });
    }
    lastScreen = state.screen;

    if (state.pendingFocus) {
      const target = document.getElementById(state.pendingFocus) || (state.pendingFocus === "disagree-note" ? appRoot.querySelector(".banner-info[role=status]") : null);
      state.pendingFocus = null;
      if (target) {
        if (!target.hasAttribute("tabindex") && !/^(BUTTON|INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) target.setAttribute("tabindex", "-1");
        target.focus({ preventScroll: false });
      }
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
      hints: null, hintsShown: 0, hintsLoading: false, hintNotice: null, hintSource: null,
      busy: false, error: null, screen: "recall"
    });
    render();
  }

  function startJudgeDemo() {
    state.ui = "en";
    state.answerLang = "en";
    beginSession(true);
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
      state.hints = null; state.hintsShown = 0; state.retestId = null; state.hintNotice = null; state.hintSource = null;
    }
    if (state.seenTwistIds.indexOf(attempt.twistId) === -1) state.seenTwistIds.push(attempt.twistId);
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
        state.hintsShown = 1;
        state.retestId = sample.retest_question_id;
        state.hintSource = "sample";
        state.hintNotice = null;
        state.pendingFocus = "hint-1";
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
      state.hintsShown = 1;
      state.retestId = response.retest_question_id;
      state.hintSource = response.source;
      state.hintNotice = response.notice || null;
      state.pendingFocus = "hint-1";
    } catch (error) {
      state.error = error.message;
      announce(error.message);
    }
    await refreshUsage();
    state.hintsLoading = false;
    render();
  }

  function nextHint() {
    if (state.hints && state.hintsShown < state.hints.length) {
      state.hintsShown += 1;
      state.pendingFocus = "hint-" + state.hintsShown;
      announce(t("hints.title", { n: state.hintsShown, total: state.hints.length }));
      render();
    }
  }

  function startRetest() {
    if (!state.retestId) return;
    state.retestAnswer = "";
    state.retestConfidence = 3;
    state.retestTouched = false;
    go("retest");
  }

  // --------------------------------------------------------------------- init
  async function init() {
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