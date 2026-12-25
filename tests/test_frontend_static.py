"""Static checks of the front end (no browser needed): wiring, translations, and safety rules."""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "static"
JS_FILES = ["i18n.js", "map.js", "app.js"]


def read(relative: str) -> str:
    return (STATIC / relative).read_text(encoding="utf-8")


def code_only(source: str) -> str:
    """Drop comments so that words in comments (for example 'localStorage') are not flagged."""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    return re.sub(r"(^|\s)//[^\n]*", "", source)


def table_keys(source: str, language: str) -> set[str]:
    start = source.index(f"    {language}: {{")
    end = source.index("    bn: {") if language == "en" else len(source)
    return set(re.findall(r'^\s+"([\w.]+)":', source[start:end], re.M))


def test_index_references_existing_files():
    html = read("index.html")
    for reference in re.findall(r'(?:src|href)="/static/([^"]+)"', html):
        assert (STATIC / reference).is_file(), reference
    assert 'rel="icon"' in html and '<html lang="en">' in html and "viewport" in html


def test_index_has_no_inline_script_or_style():
    html = read("index.html")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", html)      # every <script> loads a file
    assert " style=" not in html and "<style" not in html and " onclick=" not in html


@pytest.mark.parametrize("name", JS_FILES)
def test_javascript_uses_no_storage_inline_styles_or_unsafe_html(name):
    code = code_only(read(f"js/{name}"))
    for forbidden in ("localStorage", "sessionStorage", "document.cookie", "indexedDB", "innerHTML", "outerHTML",
                      "insertAdjacentHTML", "eval(", "new Function", 'setAttribute("style"', ".style.cssText"):
        assert forbidden not in code, f"{name} uses {forbidden}"


def test_front_end_makes_no_external_requests():
    for relative in ["index.html", "css/style.css"] + [f"js/{n}" for n in JS_FILES]:
        text = code_only(read(relative))
        urls = [u for u in re.findall(r"https?://[^\s\"')]+", text) if "www.w3.org" not in u]
        assert urls == [], (relative, urls)
    assert "@import" not in read("css/style.css") and "@font-face" not in read("css/style.css")


def test_english_and_bangla_tables_have_the_same_keys():
    source = read("js/i18n.js")
    en, bn = table_keys(source, "en"), table_keys(source, "bn")
    assert en == bn, (sorted(en - bn), sorted(bn - en))


def test_every_translation_key_used_by_the_code_exists():
    source = read("js/i18n.js")
    keys = table_keys(source, "en")
    code = code_only(read("js/app.js") + read("js/map.js"))

    # Keys written out in full in the code. A trailing dot marks a prefix that is completed at run time.
    literal = {k for k in re.findall(r'\bt\(\s*"([\w.]+)"', code) if not k.endswith(".")}
    dotted = set(re.findall(
        r'"((?:nav|lang|btn|status|home|pick|demo|step|twist|retest|answer|confidence|privacy|usage|result|ribbon|fallback|verdict|'
        r'why|evidence|misconception|answers|disagree|hints|next|compare|progress|details|conf|history|map|state|about|error|row|well|headline|insight|pattern|tour)'
        r'\.[A-Za-z0-9_.]*[A-Za-z0-9_])"', code))

    # Keys the code builds at run time ("verdict." + name, "confidence." + number, ...): list every expansion.
    results = ("understood", "memorized_maybe", "foundation_gap")
    expanded = {f"verdict.{r}" for r in results} | {f"verdict.{r}.desc" for r in results}
    expanded |= {f"state.{r}" for r in results} | {"state.untested"}
    expanded |= {f"progress.next.{r}" for r in results[1:]} | {"progress.next.untested"}
    expanded |= {f"confidence.{n}" for n in range(1, 6)} | {f"pick.lang.{c}" for c in ("en", "bn", "banglish")}
    expanded |= {f"step.{s}" for s in ("recall", "twist", "result")}
    expanded |= {f"headline.{r}.{who}" for r in results for who in ("you", "they")} | {f"insight.{r}" for r in results}

    missing = sorted((literal | dotted | expanded) - keys)
    assert len(literal | dotted) > 40                                   # the scan itself found the keys
    assert missing == [], missing


def test_demo_judge_button_text_matches_the_readme():
    assert '"home.demo": "Try Judge Demo (English)"' in read("js/i18n.js")
    readme = (STATIC.parent / "README.md").read_text(encoding="utf-8")
    assert readme.splitlines()[0] == "Judges: click 'Try Judge Demo', no login needed."


def test_bangla_is_marked_as_a_draft_not_reviewed():
    source = read("js/i18n.js")
    assert "NOT been reviewed by a native speaker" in source or "have NOT been reviewed" in source
    assert "has not been reviewed by a native speaker" in source.replace("কোনো বাংলাভাষী বিশেষজ্ঞ এখনো পর্যালোচনা করেননি", "")