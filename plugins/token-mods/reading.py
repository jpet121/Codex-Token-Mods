"""Write chunked whole-source notes, including PDF text; report every coverage gap."""

from pathlib import Path
from runner import run_worker
from store import DATA, save_original
from integrity import read_source


def pdf_text(path, gaps):
    from pypdf import PdfReader

    if path.stat().st_size > 32000000:
        raise ValueError("PDF exceeds 32 MB; use an explicit page/text export.")
    from io import BytesIO

    raw, _, _ = read_source(path, 0, 32000000, DATA / "results")
    reader = PdfReader(BytesIO(raw))
    texts = []
    for i, page in enumerate(reader.pages[:200]):
        content = page.extract_text()
        if not content:
            gaps.append(
                dict(page=i + 1, reason="No text layer; visual/OCR inspection required")
            )
        texts.append(
            f"=== Original PDF page {i + 1} ===\n"
            + (content or "[No text layer; use visual/OCR inspection]")
        )
    if len(reader.pages) > 200:
        gaps.append(
            dict(
                pages=[201, len(reader.pages)],
                reason="200-page extraction cap; use page ranges",
            )
        )
    text = "\n".join(texts)
    kind = "PDF text layer; page labels refer to original PDF"
    return text, kind


def note_parts(p, path, text, kind, gaps, maximum):
    reports = []
    for start in range(0, min(len(text), maximum), 120000):
        end = min(start + 120000, len(text), maximum)
        part = (
            f"Original source: {path}\nCoverage: decoded characters [{start},{end}) of {len(text)}. {kind}\n"
            + text[start:end]
        )
        file = save_original(part, "txt")
        try:
            r = run_worker(
                "Write source notes for this part, retaining original references and everything needed for: "
                + p["question"],
                p.get("module", "input-router"),
                p.get("session", ""),
                model=p.get("model"),
                effort=p.get("effort") or "low",
                file=file,
                timeout=p.get("timeout"),
            )
        except Exception as e:
            r = dict(accepted=False, brief="", usage=None, error=str(e))
        reports.append(r)
        if not r["accepted"]:
            gaps.append(
                dict(
                    start=start,
                    end=end,
                    reason=r.get("error") or r.get("status", "worker failure"),
                )
            )
    return reports


def source_notes(p):
    path = Path(p["path"]).resolve()
    gaps = []
    if path.suffix.lower() == ".pdf":
        text, kind = pdf_text(path, gaps)
    else:
        if path.stat().st_size > 8_000_000:
            raise ValueError(
                "Source exceeds 8 MB. Use bounded range reads or a text export."
            )
        raw, _, _ = read_source(path, 0, 8_000_000, DATA / "results")
        if b"\0" in raw:
            raise ValueError("Binary source needs a text export.")
        text = raw.decode("utf-8-sig", errors="replace")
        kind = "UTF-8 text; character offsets refer to the original decoded source"
    maximum = 960000
    if len(text) > maximum:
        gaps.append(
            dict(
                start=maximum,
                end=len(text),
                reason="explicit 960k-character coverage cap",
            )
        )
    reports = note_parts(p, path, text, kind, gaps, maximum)
    return notes_document(path, text, kind, gaps, maximum, reports)


def notes_document(path, text, kind, gaps, maximum, reports):
    accepted = [r["brief"] for r in reports if r["accepted"]]
    body = "\n\n".join(
        f"## Part {i + 1}\n" + r["brief"]
        for i, r in enumerate(reports)
    )
    evidence = save_original(body, "txt")
    return dict(
        accepted=bool(accepted),
        partial=bool(gaps),
        brief=body,
        source=str(path),
        coverage=dict(
            characters=min(len(text), maximum),
            total_characters=len(text),
            kind=kind,
        ),
        gaps=gaps,
        evidence=evidence,
        worker_usage=[r.get("usage") for r in reports],
        usage=None,
        usage_complete=False,
        note=(
            "Per-worker provider counts are separate; "
            "no aggregate count is fabricated for a failed part."
        ),
    )
