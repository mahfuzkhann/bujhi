/* Interface strings (EN / বাংলা).
 * The INTERFACE language is separate from the ANSWER language (en / bn / banglish).
 * All Bangla strings are drafts: they have NOT been reviewed by a native speaker.
 * Educational content (questions, concept and misconception names) is NOT here:
 * it comes from content.json through /api/content. */
(function () {
  "use strict";

  const STRINGS = {
    en: {
      "tagline": "Build beyond the right answer",
      "loading": "Loading…",
      "fatal.title": "Bujhi could not load",
      "nav.home": "Bujhi home",
      "nav.progress": "Progress",
      "lang.label": "Interface language",
      "btn.continue": "Continue",
      "btn.back": "Back",
      "btn.submit": "See my result",
      "status.judging": "Checking your answers…",

      "home.headline": "Do you understand it, or did you memorize it?",
      "home.lede": "Answer one idea in two situations. Bujhi shows the difference.",
      "home.start": "Start learning",
      "home.demo": "Try Judge Demo (English)",

      "pick.title": "What do you want to practise?",
      "pick.answerLang": "Answer in",
      "pick.lang.en": "English",
      "pick.lang.bn": "Bangla",
      "pick.lang.banglish": "Banglish",
      "pick.banglishNote": "Banglish means Bangla written using English letters.",
      "pick.usage": "{remaining} of {limit} live AI answers left in this demo (shared by all visitors).",
      "pick.usageNone": "The live AI limit has been reached. You will see saved examples.",

      "demo.label": "Demo with saved examples. No AI call.",
      "demo.sample": "Load sample: {label}",
      "demo.unavailable": "Saved demo data is not available here. You can still type your own answers.",

      "step.label": "Step {n} of 3: {name}",
      "step.recall": "Recall",
      "step.twist": "Twist",
      "step.result": "Result",
      "twist.over": "New situation",
      "retest.over": "New question",
      "retest.loadSample": "Load saved sample answer",
      "answer.label": "Your answer",
      "answer.hint": "Write in your own words.",
      "answer.count": "{n} / {max}",
      "answer.empty": "Please write an answer first.",
      "answer.tooLong": "Your answer is too long. The limit is {max} characters.",
      "confidence.label": "How sure are you?",
      "confidence.help": "Choose before you submit.",
      "confidence.unset": "Move the slider to choose",
      "confidence.required": "Please choose how sure you are.",
      "confidence.1": "Not confident",
      "confidence.2": "Slightly confident",
      "confidence.3": "Somewhat confident",
      "confidence.4": "Confident",
      "confidence.5": "Very confident",
      "privacy.inline": "Your answer is sent to Gemini to be checked.",
      "usage.warn": "The live AI limit has been reached. You will see a saved example instead.",

      "result.over.live": "Your result",
      "result.over.retest": "Re-test result",
      "result.over.sample": "Example result",
      "result.over.fallback": "Saved example",
      "result.announce": "Result ready: {verdict}",
      "ribbon.sample": "Demo example: {label}. This is not your answer.",
      "ribbon.fallback": "A saved example is shown instead of your result. The sample student wrote:",
      "fallback.bn": "লাইভ AI এখন ব্যস্ত, একটি সংরক্ষিত উদাহরণ দেখানো হচ্ছে।",
      "fallback.limit.bn": "এই ডেমোর লাইভ AI সীমা শেষ, একটি সংরক্ষিত উদাহরণ দেখানো হচ্ছে।",
      "verdict.understood": "Understood",
      "verdict.memorized_maybe": "Maybe memorized",
      "verdict.foundation_gap": "Foundation gap",
      "verdict.understood.desc": "Your answers fit with understanding.",
      "verdict.memorized_maybe.desc": "This may suggest the answer was memorized.",
      "verdict.foundation_gap.desc": "There may be a gap in the basic idea.",
      "why.title": "Why this result?",
      "why.note": "An indicator from two questions, not a diagnosis.",
      "evidence.title": "From the twist answer",
      "evidence.titleSample": "From the sample's twist answer",
      "misconception.title": "Possible misconception",
      "answers.title": "Submitted answers",
      "answers.titleSample": "Sample student's answers",
      "answers.recall": "Recall",
      "answers.twist": "Twist",
      "disagree.title": "Disagree with this result?",
      "disagree.button": "I disagree",
      "disagree.recorded": "Noted for this session only. It does not change the result and does not show the AI was wrong.",
      "disagree.undo": "Undo",

      "hints.get": "Get a hint",
      "hints.loading": "Preparing a hint…",
      "hints.label": "Hint {n} of {total}",
      "hints.next": "Next hint",
      "hints.prev": "Previous hint",
      "hints.saved": "This hint comes from a saved example.",
      "hints.newQuestion": "Try a new question",
      "retest.none": "There are no more new questions for this concept.",
      "next.another": "Try another question",
      "next.progress": "See your progress",
      "next.concept": "Practise another concept",

      "compare.title": "Before and after",
      "compare.recall": "Recall",
      "compare.first": "First twist",
      "compare.new": "New twist",
      "compare.correct": "Correct",
      "compare.notCorrect": "Not correct",
      "compare.improved": "The new answer was judged correct. That may suggest progress, but one more question cannot prove learning.",
      "compare.stayCorrect": "Correct again. That fits with understanding, but it is not proof.",
      "compare.worse": "This time the answer was not judged correct. It could be a slip or a gap. One question is not conclusive.",
      "compare.stayWrong": "Still not judged correct. The idea may need more practice, but this is not certain.",

      "progress.title": "Your progress",
      "progress.demoNote": "Includes demo examples.",
      "progress.tab.summary": "Summary",
      "progress.tab.map": "Learning map",
      "progress.empty": "Nothing here yet. Answer a question pair to see your progress.",
      "progress.next": "Practise next",
      "progress.next.foundation_gap": "You may have a gap here.",
      "progress.next.memorized_maybe": "Try it again in a new situation.",
      "progress.next.untested": "Not tested yet.",
      "progress.next.done": "You have tested every concept so far. Pick any one to practise again.",
      "progress.practise": "Practise {name}",
      "progress.home": "Back to start",
      "progress.clear": "Clear session",
      "details.title": "Details",
      "details.familiar": "Familiar questions (recall) correct: {k} of {n}",
      "details.new": "New-situation questions (twist) correct: {k} of {n}",
      "details.gap": "Memorization gap: {value} percentage points",
      "details.gapPos": "Recall was judged correct more often than twist. That may suggest some answers were memorized.",
      "details.gapZero": "Recall and twist were judged correct equally often.",
      "details.gapNeg": "Twist was judged correct more often than recall.",
      "details.firstOnly": "Only first attempts are counted.",
      "details.limit": "A few questions in one session are a rough indicator, not a measurement.",
      "conf.over": "In {k} of {n} first attempts you felt sure (4 or 5) but the twist answer was not judged correct.",
      "conf.under": "In {k} of {n} first attempts you doubted yourself (1 or 2) although the twist answer was judged correct.",
      "conf.aligned": "Your confidence looked broadly in line with your twist results.",
      "history.title": "Session history",
      "history.initial": "First attempt",
      "history.retest": "Re-test",
      "history.sample": "demo example",
      "history.fallback": "saved example, not counted",
      "history.disagreed": "you disagreed",

      "map.title": "Learning map",
      "map.help": "Concepts are grouped by level. Each one builds on the concepts listed on its card. Select a concept to practise it.",
      "map.level": "Level {n}",
      "map.builds": "Builds on: {names}",
      "map.start": "A starting point",
      "state.understood": "Understood",
      "state.memorized_maybe": "Maybe memorized",
      "state.foundation_gap": "Foundation gap",
      "state.untested": "Not tested yet",

      "about.summary": "About and privacy",
      "about.privacy": "Your answers are sent to the Gemini API to be checked. They are not stored in a student database, and your session lives only in this browser tab.",
      "about.indicator": "Bujhi gives educational indicators, not diagnoses. Two questions cannot prove what a student understands.",
      "about.draft": "Bujhi is a hackathon prototype. The Bangla text is a draft and has not been reviewed by a native speaker.",
      "error.network": "Could not reach the server. Check your connection and try again.",
      "error.generic": "Something went wrong. Please try again."
    },

    bn: {
      "tagline": "শুধু সঠিক উত্তর নয়, বোঝার পথে এগিয়ে চলো",
      "loading": "লোড হচ্ছে…",
      "fatal.title": "বুঝি লোড করা যায়নি",
      "nav.home": "বুঝি হোম",
      "nav.progress": "অগ্রগতি",
      "lang.label": "ইন্টারফেসের ভাষা",
      "btn.continue": "এগিয়ে যাও",
      "btn.back": "পেছনে",
      "btn.submit": "ফলাফল দেখো",
      "status.judging": "তোমার উত্তর যাচাই হচ্ছে…",

      "home.headline": "তুমি কি বুঝেছ, নাকি মুখস্থ করেছ?",
      "home.lede": "একটি ধারণার প্রশ্ন দুটি পরিস্থিতিতে করো। বুঝি পার্থক্যটা দেখাবে।",
      "home.start": "শেখা শুরু করো",
      "home.demo": "জাজ ডেমো চালাও (ইংরেজি)",

      "pick.title": "কী অনুশীলন করতে চাও?",
      "pick.answerLang": "উত্তর দেবে",
      "pick.lang.en": "ইংরেজি",
      "pick.lang.bn": "বাংলা",
      "pick.lang.banglish": "বাংলিশ",
      "pick.banglishNote": "বাংলিশ মানে ইংরেজি অক্ষরে লেখা বাংলা।",
      "pick.usage": "এই ডেমোতে {limit}টির মধ্যে {remaining}টি লাইভ AI উত্তর বাকি (সব দর্শকের জন্য মিলিয়ে)।",
      "pick.usageNone": "লাইভ AI-এর সীমা শেষ। তুমি সংরক্ষিত উদাহরণ দেখবে।",

      "demo.label": "সংরক্ষিত উদাহরণসহ ডেমো। কোনো AI কল হয় না।",
      "demo.sample": "নমুনা লোড করো: {label}",
      "demo.unavailable": "এখানে সংরক্ষিত ডেমো তথ্য নেই। তবে তুমি নিজের উত্তর লিখতে পারো।",

      "step.label": "ধাপ {n}/৩: {name}",
      "step.recall": "রিকল",
      "step.twist": "টুইস্ট",
      "step.result": "ফলাফল",
      "twist.over": "নতুন পরিস্থিতি",
      "retest.over": "নতুন প্রশ্ন",
      "retest.loadSample": "সংরক্ষিত নমুনা উত্তর লোড করো",
      "answer.label": "তোমার উত্তর",
      "answer.hint": "নিজের ভাষায় লেখো।",
      "answer.count": "{n} / {max}",
      "answer.empty": "আগে একটি উত্তর লেখো।",
      "answer.tooLong": "তোমার উত্তর অনেক বড়। সর্বোচ্চ {max} অক্ষর লেখা যাবে।",
      "confidence.label": "তুমি কতটা নিশ্চিত?",
      "confidence.help": "জমা দেওয়ার আগে বেছে নাও।",
      "confidence.unset": "বাছতে স্লাইডার সরাও",
      "confidence.required": "তুমি কতটা নিশ্চিত তা বেছে নাও।",
      "confidence.1": "মোটেই নিশ্চিত নই",
      "confidence.2": "একটু নিশ্চিত",
      "confidence.3": "মোটামুটি নিশ্চিত",
      "confidence.4": "নিশ্চিত",
      "confidence.5": "খুবই নিশ্চিত",
      "privacy.inline": "তোমার উত্তর যাচাইয়ের জন্য Gemini-তে পাঠানো হয়।",
      "usage.warn": "লাইভ AI-এর সীমা শেষ। এর বদলে একটি সংরক্ষিত উদাহরণ দেখাবে।",

      "result.over.live": "তোমার ফলাফল",
      "result.over.retest": "পুনঃপরীক্ষার ফলাফল",
      "result.over.sample": "উদাহরণ ফলাফল",
      "result.over.fallback": "সংরক্ষিত উদাহরণ",
      "result.announce": "ফলাফল প্রস্তুত: {verdict}",
      "ribbon.sample": "ডেমো উদাহরণ: {label}। এটি তোমার উত্তর নয়।",
      "ribbon.fallback": "তোমার ফলাফলের বদলে একটি সংরক্ষিত উদাহরণ দেখানো হচ্ছে। নমুনা শিক্ষার্থী লিখেছিল:",
      "fallback.bn": "লাইভ AI এখন ব্যস্ত, একটি সংরক্ষিত উদাহরণ দেখানো হচ্ছে।",
      "fallback.limit.bn": "এই ডেমোর লাইভ AI সীমা শেষ, একটি সংরক্ষিত উদাহরণ দেখানো হচ্ছে।",
      "verdict.understood": "বুঝেছ",
      "verdict.memorized_maybe": "হয়তো মুখস্থ",
      "verdict.foundation_gap": "ভিত্তিতে ঘাটতি",
      "verdict.understood.desc": "তোমার উত্তর বোঝার সাথে মেলে।",
      "verdict.memorized_maybe.desc": "এটি ইঙ্গিত দিতে পারে যে উত্তরটি মুখস্থ ছিল।",
      "verdict.foundation_gap.desc": "মৌলিক ধারণায় ঘাটতি থাকতে পারে।",
      "why.title": "এই ফলাফল কেন?",
      "why.note": "দুটি প্রশ্ন থেকে পাওয়া একটি ইঙ্গিত, নিশ্চিত রোগনির্ণয় নয়।",
      "evidence.title": "টুইস্ট উত্তর থেকে",
      "evidence.titleSample": "নমুনার টুইস্ট উত্তর থেকে",
      "misconception.title": "সম্ভাব্য ভুল ধারণা",
      "answers.title": "জমা দেওয়া উত্তর",
      "answers.titleSample": "নমুনা শিক্ষার্থীর উত্তর",
      "answers.recall": "রিকল",
      "answers.twist": "টুইস্ট",
      "disagree.title": "এই ফলাফলের সাথে একমত নও?",
      "disagree.button": "আমি একমত নই",
      "disagree.recorded": "শুধু এই সেশনের জন্য নোট করা হলো। এটি ফলাফল বদলায় না, আর এতে AI ভুল ছিল তা প্রমাণ হয় না।",
      "disagree.undo": "বাতিল করো",

      "hints.get": "একটি হিন্ট নাও",
      "hints.loading": "হিন্ট তৈরি হচ্ছে…",
      "hints.label": "হিন্ট {n}/{total}",
      "hints.next": "পরের হিন্ট",
      "hints.prev": "আগের হিন্ট",
      "hints.saved": "এই হিন্ট একটি সংরক্ষিত উদাহরণ থেকে নেওয়া।",
      "hints.newQuestion": "নতুন প্রশ্ন করো",
      "retest.none": "এই ধারণার জন্য আর নতুন প্রশ্ন নেই।",
      "next.another": "আরেকটি প্রশ্ন করো",
      "next.progress": "তোমার অগ্রগতি দেখো",
      "next.concept": "আরেকটি ধারণা অনুশীলন করো",

      "compare.title": "আগে ও পরে",
      "compare.recall": "রিকল",
      "compare.first": "প্রথম টুইস্ট",
      "compare.new": "নতুন টুইস্ট",
      "compare.correct": "সঠিক",
      "compare.notCorrect": "সঠিক নয়",
      "compare.improved": "নতুন উত্তর সঠিক বিবেচিত হয়েছে। এটি অগ্রগতির ইঙ্গিত হতে পারে, তবে আরও একটি প্রশ্নে শেখা প্রমাণ হয় না।",
      "compare.stayCorrect": "আবারও সঠিক। এটি বোঝার সাথে মেলে, তবে প্রমাণ নয়।",
      "compare.worse": "এবার উত্তর সঠিক বিবেচিত হয়নি। এটি ভুল করে ফেলা বা ঘাটতি দুটোই হতে পারে। একটি প্রশ্ন নিশ্চিত করে না।",
      "compare.stayWrong": "এবারও সঠিক বিবেচিত হয়নি। ধারণাটি আরও অনুশীলন চাইতে পারে, তবে এটি নিশ্চিত নয়।",

      "progress.title": "তোমার অগ্রগতি",
      "progress.demoNote": "ডেমো উদাহরণ ধরা হয়েছে।",
      "progress.tab.summary": "সারসংক্ষেপ",
      "progress.tab.map": "শেখার মানচিত্র",
      "progress.empty": "এখনো কিছু নেই। অগ্রগতি দেখতে একজোড়া প্রশ্নের উত্তর দাও।",
      "progress.next": "এরপর অনুশীলন করো",
      "progress.next.foundation_gap": "এখানে ঘাটতি থাকতে পারে।",
      "progress.next.memorized_maybe": "নতুন পরিস্থিতিতে আবার চেষ্টা করো।",
      "progress.next.untested": "এখনো পরীক্ষা হয়নি।",
      "progress.next.done": "এখন পর্যন্ত সব ধারণা পরীক্ষা হয়েছে। যেকোনোটি আবার অনুশীলন করতে পারো।",
      "progress.practise": "{name} অনুশীলন করো",
      "progress.home": "শুরুতে ফেরো",
      "progress.clear": "সেশন মুছে ফেলো",
      "details.title": "বিস্তারিত",
      "details.familiar": "চেনা প্রশ্ন (রিকল) সঠিক: {n}-এর মধ্যে {k}",
      "details.new": "নতুন পরিস্থিতির প্রশ্ন (টুইস্ট) সঠিক: {n}-এর মধ্যে {k}",
      "details.gap": "মুখস্থ-ব্যবধান: {value} শতাংশ-পয়েন্ট",
      "details.gapPos": "রিকল টুইস্টের চেয়ে বেশিবার সঠিক বিবেচিত হয়েছে। এটি ইঙ্গিত দিতে পারে যে কিছু উত্তর মুখস্থ ছিল।",
      "details.gapZero": "রিকল ও টুইস্ট সমানবার সঠিক বিবেচিত হয়েছে।",
      "details.gapNeg": "টুইস্ট রিকলের চেয়ে বেশিবার সঠিক বিবেচিত হয়েছে।",
      "details.firstOnly": "শুধু প্রথম চেষ্টাগুলো গোনা হয়েছে।",
      "details.limit": "এক সেশনের অল্প কয়েকটি প্রশ্ন একটি মোটামুটি ইঙ্গিত, নিখুঁত পরিমাপ নয়।",
      "conf.over": "{n}টি প্রথম চেষ্টার মধ্যে {k}টিতে তুমি নিশ্চিত (৪ বা ৫) ছিলে, কিন্তু টুইস্ট উত্তর সঠিক বিবেচিত হয়নি।",
      "conf.under": "{n}টি প্রথম চেষ্টার মধ্যে {k}টিতে তুমি নিজেকে সন্দেহ করেছ (১ বা ২), যদিও টুইস্ট উত্তর সঠিক বিবেচিত হয়েছে।",
      "conf.aligned": "তোমার আত্মবিশ্বাস মোটামুটি টুইস্ট উত্তরের ফলের সাথে মিলেছে।",
      "history.title": "সেশনের ইতিহাস",
      "history.initial": "প্রথম চেষ্টা",
      "history.retest": "পুনঃপরীক্ষা",
      "history.sample": "ডেমো উদাহরণ",
      "history.fallback": "সংরক্ষিত উদাহরণ, গোনা হয়নি",
      "history.disagreed": "তুমি একমত হওনি",

      "map.title": "শেখার মানচিত্র",
      "map.help": "ধারণাগুলো স্তর অনুযায়ী সাজানো। প্রতিটি ধারণা তার কার্ডে লেখা ধারণাগুলোর ওপর দাঁড়িয়ে আছে। অনুশীলন করতে একটি ধারণা বেছে নাও।",
      "map.level": "স্তর {n}",
      "map.builds": "ভিত্তি: {names}",
      "map.start": "শুরুর ধারণা",
      "state.understood": "বুঝেছ",
      "state.memorized_maybe": "হয়তো মুখস্থ",
      "state.foundation_gap": "ভিত্তিতে ঘাটতি",
      "state.untested": "এখনো পরীক্ষা হয়নি",

      "about.summary": "পরিচিতি ও গোপনীয়তা",
      "about.privacy": "তোমার উত্তর যাচাইয়ের জন্য Gemini API-তে পাঠানো হয়। উত্তরগুলো কোনো শিক্ষার্থী ডেটাবেসে জমা থাকে না, আর তোমার সেশন শুধু এই ব্রাউজার ট্যাবেই থাকে।",
      "about.indicator": "বুঝি শিক্ষামূলক ইঙ্গিত দেয়, নিশ্চিত রোগনির্ণয় নয়। দুটি প্রশ্ন দিয়ে কেউ কী বুঝেছে তা প্রমাণ করা যায় না।",
      "about.draft": "বুঝি একটি হ্যাকাথন প্রোটোটাইপ। বাংলা লেখাগুলো খসড়া এবং কোনো বাংলাভাষী বিশেষজ্ঞ এখনো পর্যালোচনা করেননি।",
      "error.network": "সার্ভারে পৌঁছানো যায়নি। সংযোগ দেখে আবার চেষ্টা করো।",
      "error.generic": "কিছু একটা ভুল হয়েছে। আবার চেষ্টা করো।"
    }
  };

  let current = "en";
  const BANGLA_DIGITS = "০১২৩৪৫৬৭৮৯";

  /** In the Bangla interface show numbers with Bangla digits (০-৯), otherwise leave them alone. */
  function num(value) {
    const text = String(value);
    return current === "bn" ? text.replace(/[0-9]/g, function (d) { return BANGLA_DIGITS[Number(d)]; }) : text;
  }

  /** Look up a string and fill {placeholders}. Falls back to English, then to the key. */
  function t(key, vars) {
    const table = STRINGS[current] || STRINGS.en;
    let text = table[key];
    if (text === undefined) text = STRINGS.en[key];
    if (text === undefined) return key;
    if (vars) {
      text = text.replace(/\{(\w+)\}/g, function (match, name) {
        return vars[name] !== undefined ? num(vars[name]) : match;
      });
    }
    return text;
  }

  function setLanguage(code) {
    if (!STRINGS[code]) return;
    current = code;
    document.documentElement.lang = code === "bn" ? "bn" : "en";
  }

  function getLanguage() {
    return current;
  }

  window.BujhiI18n = { t: t, num: num, setLanguage: setLanguage, getLanguage: getLanguage };
})();