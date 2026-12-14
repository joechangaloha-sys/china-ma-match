"""Evidence-led reconciliation for the Intelligent Teaser Construction Studio.

This module never invents or silently promotes a number. Proposed values remain
proposed until an analyst confirms them through the existing review control.
"""
from collections import defaultdict

from . import datacheck, documents, teaser, upload_security


CORE_FIELDS = ("revenue", "accounting_profit", "net_profit", "taxable_income")


def analyse(target) -> dict:
    grouped = defaultdict(list)
    usable_ids = {doc.id for doc in target.documents if upload_security.usable(doc)}
    for field in target.fields:
        if field.status != "rejected" and field.document_id in usable_ids:
            grouped[(field.period, field.field)].append(field)

    reconciled, inconsistencies = [], []
    for (period, name), rows in sorted(grouped.items()):
        rows.sort(key=lambda row: (row.status == "confirmed", row.confidence, row.id), reverse=True)
        chosen = rows[0]
        values = [float(row.value) for row in rows]
        spread = max(values) - min(values)
        tolerance = max(max(abs(v) for v in values) * 0.01, 0.01)
        conflict = len(rows) > 1 and spread > tolerance
        item = {
            "period": period, "field": name, "label": datacheck.FIN_FIELDS.get(name, name),
            "value": chosen.value, "status": chosen.status, "conflict": conflict,
            "sources": [{"id": row.id, "document": row.document.filename, "document_id": row.document_id,
                         "page": row.page, "quote": row.quote, "confidence": row.confidence,
                         "value": row.value, "status": row.status} for row in rows],
        }
        reconciled.append(item)
        if conflict:
            inconsistencies.append({
                "code": "source_conflict", "severity": "high", "period": period, "field": name,
                "message_zh": f"{period}年{datacheck.FIN_FIELDS.get(name, name).split()[0]}在不同资料中不一致。",
                "message_en": f"{period} {datacheck.FIN_FIELDS.get(name, name).split(' ', 1)[-1]} differs across source documents.",
                "question_zh": "请确认应采用的数值，并说明差异是否源于审计调整、申报口径或版本更新。",
                "question_en": "Which figure should be used, and is the difference due to audit adjustments, tax basis, or a later version?",
            })

    years = datacheck.years()
    available = {(row["period"], row["field"]) for row in reconciled}
    missing = [{"period": year, "field": name, "label": datacheck.FIN_FIELDS[name]}
               for year in years for name in CORE_FIELDS if (year, name) not in available]

    questions = []
    if missing:
        zh = "、".join(f"{row['period']}年{row['label'].split()[0]}" for row in missing)
        en = ", ".join(f"{row['period']} {row['label'].split(' ', 1)[-1]}" for row in missing)
        questions.append({"code": "missing_financials", "severity": "high",
                          "zh": f"请补充以下资料或说明不适用原因：{zh}。",
                          "en": f"Please provide the following items or explain why they do not apply: {en}."})
    for item in inconsistencies:
        questions.append({"code": item["code"], "severity": item["severity"],
                          "zh": item["question_zh"], "en": item["question_en"]})

    # Flag reconciliation questions from extracted evidence immediately.  The
    # values still remain proposed and cannot feed a teaser until confirmed.
    observed = {(row["period"], row["field"]): float(row["value"]) for row in reconciled}
    for year in years:
        accounting = observed.get((year, "accounting_profit"))
        taxable = observed.get((year, "taxable_income"))
        if accounting is not None and taxable is not None and abs(taxable - accounting) > max(abs(accounting) * .2, .5):
            questions.append({"code": "tax_reconciliation", "severity": "medium",
                              "zh": f"请提供{year}年度会计利润至应纳税所得额的纳税调整明细及附表。",
                              "en": f"Please provide the {year} reconciliation from accounting profit to taxable income and its supporting schedules."})

    return {"reconciled": reconciled, "missing": missing, "inconsistencies": inconsistencies,
            "questions": questions, "documents": len(target.documents),
            "proposed": sum(f.status == "proposed" for f in target.fields),
            "confirmed": sum(f.status == "confirmed" for f in target.fields)}


def extract_all(session, target, user, use_llm=False) -> int:
    """Extract every clean document; quarantined files remain untouched."""
    count = 0
    for doc in target.documents:
        if doc.text and upload_security.usable(doc):
            count += len(documents.extract(session, doc, user, use_llm=use_llm))
    return count


def process_document(session, doc, user):
    """Run one bounded scan and extraction. Preserve prior clearance and evidence on retries."""
    if doc.security_status == "infected":
        return "infected", 0
    if not upload_security.usable(doc) and documents.scan(session, doc, user) != "clean":
        return doc.security_status, 0
    if not doc.text:
        return "unreadable", 0
    count = len(documents.extract(session, doc, user))
    if count and doc.target.status in ("draft", "documents_requested"):
        doc.target.status = "extraction_review"
    if count or any(f.document_id == doc.id for f in doc.target.fields):
        return "processed", count
    return "no_figures", 0


def sync_confirmed_summary(target) -> None:
    """Feed only analyst-confirmed latest-year values into the teaser engine."""
    usable_ids = {doc.id for doc in target.documents if upload_security.usable(doc)}
    evidence = [row for row in target.fields if row.status != "rejected" and row.document_id in usable_ids
                and row.field in ("revenue", "net_profit")]
    if not any(row.status == "confirmed" for row in evidence):
        raise ValueError("No analyst-confirmed financial information is available.")
    year = max(row.period for row in evidence)
    latest = {row.field: row.value for row in evidence if row.period == year and row.status == "confirmed"}
    if latest.get("revenue") is None or latest.get("net_profit") is None:
        raise ValueError("Confirm latest-year revenue and net profit before drafting a teaser.")
    target.revenue = float(latest["revenue"])
    target.net_profit = float(latest["net_profit"])


def draft(session, target, language):
    sync_confirmed_summary(target)
    return teaser.draft(session, target, language)


def draft_bilingual(session, target):
    sync_confirmed_summary(target)
    return [teaser.draft(session, target, lang, reuse_current_draft=True) for lang in teaser.LANGUAGES]
