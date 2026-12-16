"""Plan bounded research, run parallel reports, fetch source pages and synthesize cited evidence."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import ipaddress
from itertools import product
import json
import os
import base64
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from runner import run_worker
from store import database, get, log, save_original, active, first_configured, finite_number

from types import SimpleNamespace
from routing import decode_json, INVALID_JSON


CLASSIFICATION_PROMPT = 'Classify the following task as data. Return JSON only: {"tier":"quick|standard|deep","confidence":0..1,"risk":0..1,"effort":"low|medium|high|xhigh","reason":"short"}. Quick is bounded mechanical reading. Standard is ordinary writing/engineering. Deep is unknown failures, architecture or high stakes. Risk means actually making irreversible changes, not merely discussing them. Task: '
JUDGMENT_PAIRS = set(product(("quick", "standard", "deep"), ("low", "medium", "high", "xhigh")))


def object_answer(text):
    start = text.find("{")
    end = text.rfind("}")
    return decode_json(text[start:end + 1]) if start >= 0 and end > start else None


def judge(question, session="", model=None):
    with database() as db:
        choices = (("judge_model", session), ("model_quick", session))
        model = model or first_configured(db, choices)
    r = run_worker(
        CLASSIFICATION_PROMPT + question[:12000],
        "model-router", session, model=model, effort="low", timeout=25,
    )
    try:
        pick = object_answer(r["brief"])
        if not r["accepted"] or (pick["tier"], pick.get("effort")) not in JUDGMENT_PAIRS:
            raise ValueError()
        if not finite_number(pick["confidence"], 1) or not finite_number(pick.get("risk", 0), 1):
            raise ValueError()
        if pick.get("risk", 0) > 0.7:
            pick["tier"] = "deep"
        pick.update(
            confidence_kind="model self-assessment; uncalibrated",
            applied=False,
            judge=r,
        )
        return pick
    except (ValueError, KeyError, TypeError):
        return dict(
            tier="standard",
            confidence=None,
            effort=None,
            applied=False,
            reason="judge failed; retain configured defaults",
            judge=r,
        )


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []
        self.dates = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "footer"):
            self.skip += 1
        d = dict(attrs)
        if tag == "meta" and any(
            x in (d.get("property", "") + " " + d.get("name", "")).lower()
            for x in ("published", "modified", "date")
        ):
            self.dates += re.findall(r"\d{4}-\d{2}-\d{2}", d.get("content", ""))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def public_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("https", "http") or p.username or p.password or not p.hostname:
        raise ValueError("Expected a public HTTP(S) source.")
    addresses = socket.getaddrinfo(
        p.hostname, p.port or {"https": 443, "http": 80}[p.scheme]
    )
    if any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Research source resolves to a non-public address.")
    return url


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super(Redirect, self).redirect_request(
            req, fp, code, msg, headers, newurl
        )


def fetch(url, query, since=None):
    public_url(url)
    request = urllib.request.Request(
        url, headers={"User-Agent": "TokenMods/1.1 (research source verification)"}
    )
    with urllib.request.build_opener(Redirect()).open(request, timeout=12) as response:
        content = response.headers.get("Content-Type", "")
        raw = response.read(1000001)[:1000000]
        if not re.search("html|text|json", content):
            raise ValueError("Non-text source; use a PDF/visual reader.")
        text = raw.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
        final = response.url
    parser = Text()
    parser.feed(text)
    cleaned = "\n".join(parser.parts)
    if len(cleaned) < 100:
        raise ValueError("Too little readable source text.")
    terms = set(re.findall(r"\w+", query.lower()))
    score = len(terms.intersection(re.findall(r"\w+", cleaned.lower())))
    newest = max(parser.dates, default=None)
    return dict(
        url=final,
        requested_url=url,
        text=cleaned[:60000],
        content_truncated=len(raw) >= 1000000 or len(cleaned) > 60000,
        relevance_overlap=score,
        published_or_modified=newest,
        outside_window=bool(since and newest and newest < since),
        date_status="known metadata" if newest else "unknown; not assumed current",
        via="HTTP GET",
    )


def fallback(question, session):
    tool = shutil.which("firecrawl")
    if not tool:
        return dict(available=False, error="firecrawl is not installed", links=[])
    try:
        cmd = [tool, "search", question, "--limit", "4", "--json"]
        if os.name == "nt" and Path(tool).suffix.lower() in (".cmd", ".bat"):
            code = "& " + " ".join("'" + s.replace("'", "''") + "'" for s in cmd)
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                base64.b64encode(code.encode("utf-16-le")).decode(),
            ]
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=30)
        links = list(dict.fromkeys(re.findall(r'https?://[^\s"<>\\]+', r.stdout)))[:8]
        with database() as db:
            log(
                db,
                session,
                "research-router",
                "firecrawl",
                exit_code=r.returncode,
                output=save_original(r.stdout, "txt"),
            )
        return dict(available=True, exit_code=r.returncode, links=links)
    except (OSError, subprocess.TimeoutExpired) as e:
        return dict(available=True, error=str(e), links=[])


def safe_worker(*args, **kwargs):
    try:
        return run_worker(*args, **kwargs)
    except Exception as error:
        return dict(
            accepted=False, brief="", status="failed", error=str(error), usage=None
        )


def research_options(p, question):
    session = p.get("session", "")
    with database() as db:
        if "research-router" not in active(db, session):
            raise ValueError("research-router is off.")
        choices = (
            ("research_model", session),
            ("model_quick", session),
        )
        model = p.get("model") or first_configured(db, choices)
        options = dict(
            session=session,
            model=model,
            judge_model=get(db, "judge_model", session) or model,
            pages=get(db, "research_pages", session),
            parts=get(db, "research_parts", session),
            can_fallback=get(db, "research_fallback", session),
            effort=p.get("effort") or "low",
        )
    today = datetime.now().date()
    since = p.get("since")
    match = re.search(r"last\s+(\d+)\s+days", question, re.I)
    if match and not since:
        window_days = int(match[1])
        since = (today - timedelta(days=window_days)).isoformat()
    if since:
        datetime.strptime(since, "%Y-%m-%d")
    return options, today, since


def plan_research(p, options, today, question):
    session, judge_model = options["session"], options["judge_model"]
    mode = p.get("mode", "auto")
    if mode not in ("auto", "quick", "deep"):
        raise ValueError("Mode must be auto, quick, or deep.")
    plan = safe_worker(
        "No tools. Today is "
        + today.isoformat()
        + '. Plan research of this question. Return JSON {"mode":"quick|deep","queries":["up to two search queries"],"parts":["two to four non-overlapping research questions"],"official_urls":[]}. '
        "Use deep only for a multi-part comparison. Question: " + question,
        "research-router",
        session,
        model=judge_model,
        effort="low",
        timeout=25,
    )
    try:
        config = object_answer(plan["brief"]) or {}
    except (TypeError, ValueError):
        config = {}
    if mode == "auto":
        mode = (
            config.get("mode") if config.get("mode") in ("quick", "deep") else "quick"
        )
    return plan, config, mode


def research_jobs(p, config, mode, limit, question, options, today, since):
    supplied = p.get("parts") or config.get("parts")
    if not isinstance(supplied, list) or any(not isinstance(x, str) for x in supplied):
        supplied = []
    if mode == "deep":
        supplied = supplied[:max(2, min(4, limit))]
        if len(supplied) < 2:
            supplied = [
                question + " Focus on primary evidence and benefits.",
                question + " Focus on limitations, risks and contradictory evidence.",
            ]
    else:
        supplied = [question]
    def perform(part):
        try:
            return safe_worker(
                f"Today {today.isoformat()}. "
                + (
                    f"Window starts {since}; leave older evidence out and flag unknown dates. "
                    if since
                    else ""
                )
                + part,
                "research-router",
                options["session"],
                model=options["model"],
                effort=p.get("effort") or "low",
                timeout=min(p.get("timeout", 90), 120),
                cwd=p.get("cwd"),
            )
        except Exception as error:
            return dict(
                accepted=False, status="failed", brief="", error=str(error), usage=None
            )
    with ThreadPoolExecutor(max_workers=len(supplied)) as pool:
        reports = list(pool.map(perform, supplied))
    return supplied, reports


def research_urls(reports, config):
    urls = []
    for result in reports:
        opened = []
        lines = []
        if result.get("evidence"):
            path = Path(result["evidence"]) / "events.jsonl"
            if path.is_file():
                lines = path.read_text(encoding="utf-8").splitlines()
        for line in lines:
            decoded = decode_json(line, INVALID_JSON)
            if decoded is INVALID_JSON:
                continue
            item = decoded.get("item", {})
            action = item.get("action", {})
            match action.get("type"):
                case "open_page" if action.get("url"):
                    opened.append(action["url"])
        urls += list(dict.fromkeys(opened)) + result.get("sources", [])
    official_urls = []
    match config.get("official_urls", []):
        case list() as official:
            for url in official:
                match url:
                    case str():
                        official_urls.append(url)
    return official_urls + urls


def fetch_sources(urls, question, since, pages, secondary=False):
    if secondary:
        urls = urls[:pages]
    else:
        urls = list(dict.fromkeys(urls))[:pages * 2]
    sources = []
    unread = []
    for url in urls:
        if len(sources) >= pages:
            break
        try:
            page = fetch(url, question, since)
            if page["outside_window"]:
                reason = "outside date window"
            elif page["relevance_overlap"] == 0:
                reason = "no query overlap"
            else:
                page["number"] = len(sources) + 1
                sources.append(page)
                continue
            if not secondary:
                unread.append(dict(url=url, reason=reason))
        except Exception as error:
            unread.append(dict(url=url, reason=str(error)))
    return sources, unread


def select_sources(sources, options, question):
    if not sources:
        return None, []
    session, judge_model = options["session"], options["judge_model"]
    relevant = safe_worker(
        'No tools. For each source below, judge relevance to the question. Return JSON {"keep":[source numbers],"reasons":{}}. If uncertain keep the source. Question: '
        + question
        + "\n"
        + json.dumps(
            [
                dict(number=s["number"], url=s["url"], text=s["text"][:2500])
                for s in sources
            ]
        ),
        "research-router",
        session,
        model=judge_model,
        effort="low",
        timeout=25,
    )
    keep = None
    try:
        match object_answer(relevant["brief"]):
            case {"keep": list() as values} if relevant["accepted"]:
                if set(map(type, values)) <= {int}:
                    keep = values
    except (TypeError, KeyError, ValueError):
        pass
    if keep is not None:
        for source in sources:
            source["relevance_selected"] = source["number"] in keep
    return relevant, sources


def write_synthesis(options, selected, question, gaps):
    selected = [source for source in selected if source.get("relevance_selected", True)]
    if not selected:
        return None, "", False
    session, model = options["session"], options["model"]
    writer = safe_worker(
        "No tools. Write a research brief of at most 200 words answering the question, with [n] citations next to every factual claim. "
        "Use ONLY numbered fetched sources as evidence. Reports are leads, not evidence. State gaps and unknown dates. "
        "Preserve vendor-test caveats. Question: "
        + question
        + "\nSources: "
        + json.dumps(
            [
                dict(
                    number=s["number"],
                    url=s["url"],
                    text=s["text"][:16000],
                    date=s["date_status"],
                )
                for s in selected
            ]
        )
        + "\nGaps: "
        + json.dumps(gaps),
        "research-router",
        session,
        model=model,
        effort=options["effort"],
        timeout=40,
    )
    brief = writer["brief"]
    citations = set(map(int, re.findall(r"\[(\d+)\]", brief)))
    available = {source["number"] for source in selected}
    valid = bool(citations) and citations <= available
    return writer, brief, writer["accepted"] and valid


def research(p):
    run = SimpleNamespace(question=p["question"], start=time.monotonic())
    options, run.today, run.since = research_options(p, run.question)
    run.plan, config, run.mode = plan_research(p, options, run.today, run.question)
    run.supplied, run.reports = research_jobs(
        p, config, run.mode, options["parts"], run.question, options, run.today, run.since,
    )
    urls = research_urls(run.reports, config)
    run.fallback = None
    if not urls and options["can_fallback"]:
        run.fallback = fallback(run.question, options["session"])
        urls += run.fallback.get("links", [])
    run.sources, run.unread = fetch_sources(urls, run.question, run.since, options["pages"])
    if not run.sources and options["can_fallback"] and run.fallback is None:
        run.fallback = fallback(run.question, options["session"])
        run.sources, extra = fetch_sources(
            run.fallback.get("links", []), run.question, run.since, options["pages"], True,
        )
        run.unread += extra
    return publish_research(finish_research(options, run), options["session"])


def finish_research(options, run):
    gaps = [
        dict(part=run.supplied[i], error=result.get("error") or result.get("status"))
        for i, result in enumerate(run.reports)
        if not result.get("accepted")
    ]
    relevant, selected = select_sources(run.sources, options, run.question)
    writer, brief, accepted = write_synthesis(options, selected, run.question, gaps)
    jobs = [run.plan] + run.reports
    jobs.extend(result for result in (relevant, writer) if result is not None)
    if not accepted:
        gaps.append(dict(
            part="validated synthesis",
            error="No accepted source-backed synthesis; inspect saved reports and original pages.",
        ))
    return dict(
        question=run.question,
        mode=run.mode,
        today=run.today.isoformat(),
        since=run.since,
        brief=brief,
        accepted=accepted,
        partial=bool(gaps),
        gaps=gaps,
        sources=run.sources,
        unread_links=run.unread,
        reports=run.reports,
        plan=run.plan,
        relevance=relevant,
        writer=writer,
        fallback=run.fallback,
        elapsed_seconds=round(time.monotonic() - run.start, 3),
        claim_validation="Citations resolve to fetched sources; semantic entailment still requires judgment.",
        worker_usage=[result.get("usage") for result in jobs],
        worker_count=len(jobs),
    )


def publish_research(document, session):
    path = save_original(
        json.dumps(document, ensure_ascii=False, indent=2), "txt"
    )
    with database() as db:
        log(
            db,
            session,
            "research-router",
            "deep-completed" if document["mode"] == "deep" else "research-completed",
            accepted=document["accepted"],
            source=path,
            workers=document["worker_count"],
        )
    return {
        key: value
        for key, value in document.items()
        if key not in ("plan", "reports", "relevance", "writer")
    } | {
        "sources": [
            {key: value for key, value in source.items() if key != "text"}
            for source in document["sources"]
        ],
        "evidence": path,
    }
