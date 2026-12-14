"""Evidence-led reconciliation for the Intelligent Teaser Construction Studio.

This module never invents or silently promotes a number. Proposed values remain
proposed until an analyst confirms them through the existing review control.
"""
from collections import defaultdict
import math

from . import datacheck, documents, i18n, reid, teaser, upload_security
from .taxonomy import DEAL_TYPES, FOUNDER_TRANSITION, SALE_REASONS


CORE_FIELDS = ("revenue", "accounting_profit", "net_profit", "taxable_income")


PROFILE_FIELDS = {
    "licence": ("营业执照摘要（仅主体类型与业务范围）", "Licence summary (entity type and business scope only)"),
    "ownership": ("股权结构摘要（不含股东身份）", "Ownership summary (no shareholder identities)"),
    "business": ("主营业务、产品与服务", "Business, products and services"),
    "history": ("发展历程（使用大致时期）", "Business history (approximate periods)"),
    "customers": ("主要客户类型与集中度", "Major customer segments and concentration"),
    "customer_changes": ("客户结构变化", "Changes in the customer base"),
    "customer_tenure": ("主要客户合作年限", "Length of major customer relationships"),
    "competition": ("本地市场竞争与差异化", "Local competition and differentiation"),
    "debt_note": ("债务摘要（仅金额区间及一般条款）", "Debt overview (ranges and general terms only)"),
}
DEBT_TYPES = {
    "banks": ("银行", "Banks"), "soes": ("国有企业", "State-owned enterprises"),
    "corporates": ("其他企业", "Other corporates"),
}
DEBT_STATUS = {"outstanding": ("有存续债务", "Debt outstanding"),
               "none": ("无存续债务", "No outstanding debt")}
HISTORIC_METRICS = {
    "revenue": teaser.REVENUE_EDGES, "accounting_profit": teaser.PROFIT_EDGES,
    "net_profit": teaser.PROFIT_EDGES,
}


def save_profile(target, form):
    from . import reid

    profile = {lang: {key: str(form.get(f"{key}_{lang}", "")).strip()
                      for key in PROFILE_FIELDS if str(form.get(f"{key}_{lang}", "")).strip()}
               for lang in teaser.LANGUAGES}
    for lang, content in profile.items():
        if any(len(value) > 450 for value in content.values()):
            raise ValueError("length")
        if lang == "en" and any(teaser.CJK.search(value) for value in content.values()):
            raise ValueError("language")
    status = form.get("debt_status")
    if status in DEBT_STATUS:
        profile["debt_status"] = status
    if status == "outstanding":
        profile["debt_types"] = [kind for kind in DEBT_TYPES if kind in form.getlist("debt_type")]
    else:
        for lang in teaser.LANGUAGES:
            profile[lang].pop("debt_note", None)
    if (any(profile[lang].keys() & {"licence", "ownership"} for lang in teaser.LANGUAGES)
            and not any(doc.kind in {"license", "ownership"} and upload_security.usable(doc)
                        for doc in target.documents)):
        raise ValueError("licence_source")
    if reid.check(target, profile)[1]:
        raise ValueError("identifiers")
    terms = {}
    for key, vocabulary in (("deal_type", DEAL_TYPES), ("sale_reason", SALE_REASONS),
                            ("founder_transition", FOUNDER_TRANSITION)):
        field = f"teaser_{key}"
        if field in form:
            choice = form.get(field)
            if choice not in {*vocabulary, ""}:
                raise ValueError("terms")
            terms[key] = choice
    if "teaser_founded_year" in form:
        raw_year = str(form.get("teaser_founded_year", "")).strip()
        if raw_year and (not raw_year.isascii() or not raw_year.isdigit()
                         or len(raw_year) != 4 or not 1900 <= int(raw_year) <= int(datacheck.years()[-1]) + 1):
            raise ValueError("year")
        terms["founded_year"] = int(raw_year) if raw_year else None
    for key, value in terms.items():
        setattr(target, key, value)
    target.disclosures = {**(target.disclosures or {}), "teaser_profile": profile}


def institutional_profile(target, language):
    saved = (target.disclosures or {}).get("teaser_profile") or {}
    content = dict(saved.get(language, {}))
    status = saved.get("debt_status")
    if status in DEBT_STATUS:
        content["debt_status"] = DEBT_STATUS[status][language == "en"]
    if status == "outstanding":
        types = [DEBT_TYPES[key][language == "en"] for key in saved.get("debt_types", ()) if key in DEBT_TYPES]
        if types:
            content["creditors"] = ("、" if language == "zh" else "; ").join(types)
    return content


def institutional_history(target):
    """Return three consecutive evidence-backed years as disclosure bands."""
    eligible = {doc.id for doc in target.documents if doc.kind in {"tax", "financials"}
                and upload_security.usable(doc)}
    grouped = defaultdict(list)
    for row in target.fields:
        if (row.document_id in eligible and row.field in HISTORIC_METRICS and row.status != "rejected"
                and len(row.period or "") == 4 and row.period.isascii() and row.period.isdigit()
                and math.isfinite(row.value)):
            grouped[(int(row.period), row.field)].append(row)
    if not grouped:
        return []
    latest = max(year for year, _ in grouped)
    history = []
    for year in range(latest - 2, latest + 1):
        bands = {"year": year}
        for key, edges in HISTORIC_METRICS.items():
            candidates = grouped.get((year, key), ())
            if not candidates or not any(row.status == "confirmed" for row in candidates):
                continue
            values = [row.value for row in candidates]
            if max(values) - min(values) > max(max(abs(value) for value in values) * .01, .01):
                continue
            source = max((row for row in candidates if row.status == "confirmed"),
                         key=lambda row: (row.document.kind == "tax", row.confidence, row.id))
            if key == "revenue" and source.value < 0:
                continue
            bands[key] = teaser.band(source.value, edges, "百万元")
        if not {"revenue", "net_profit"} <= bands.keys():
            return []
        history.append(bands)
    return history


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

    return {"reconciled": reconciled, "missing": missing, "inconsistencies": inconsistencies, "usable_ids": usable_ids,
            "questions": questions, "documents": len(target.documents),
            "proposed": sum(f.status == "proposed" and f.document_id in usable_ids for f in target.fields),
            "confirmed": sum(f.status == "confirmed" and f.document_id in usable_ids for f in target.fields)}


def working_draft(target, language, analysis):
    """Build an internal, in-memory preview without creating a release artefact."""
    usable = analysis["usable_ids"]
    financial_sources = {doc.id for doc in target.documents if doc.id in usable and doc.kind in {"tax", "financials"}}
    metrics = {name: datacheck.FIN_FIELDS[name] for name in HISTORIC_METRICS}
    candidates = {(row["period"], row["field"]): row for row in analysis["reconciled"]
                  if row["field"] in metrics and row["period"].isascii() and len(row["period"]) == 4
                  and row["period"].isdigit() and row["sources"][0]["document_id"] in financial_sources}
    years = sorted({period for period, _ in candidates})[-3:]
    by_year = {}
    for year in years:
        cells = {}
        for name, edges in HISTORIC_METRICS.items():
            row = candidates.get((year, name))
            if row is None:
                cells[name] = {"band": "", "status": "missing"}
            elif row["conflict"] or not math.isfinite(row["value"]) or (name == "revenue" and row["value"] < 0):
                cells[name] = {"band": "", "status": "check"}
            else:
                band = teaser.band(row["value"], edges, "百万元")
                cells[name] = {"band": i18n.val(band, language) if band != "亏损" or language == "zh" else "Loss-making",
                               "status": row["status"], "source_band": band}
        by_year[year] = cells

    latest = by_year[years[-1]] if years else {}
    facts = teaser.facts(target)
    facts.update(code_name="投资机会" if language == "zh" else "Investment opportunity",
                 revenue_band=latest.get("revenue", {}).get("source_band", "未披露"),
                 net_profit_band=latest.get("net_profit", {}).get("source_band", "未披露"))
    body = teaser.draft_offline(target, facts, language)
    if reid.check(target, body)[1]:
        body = {"headline": "匿名投资机会" if language == "zh" else "Anonymous investment opportunity",
                "summary": "", "highlights": [], "ideal_buyer": ""}
    saved = institutional_profile(target, language)
    has_corporate_source = any(doc.id in usable and doc.kind in {"license", "ownership"} for doc in target.documents)
    profile = [{"label": PROFILE_FIELDS[key][language == "en"], "text": value}
               for key, value in saved.items() if key in PROFILE_FIELDS
               and (key not in {"licence", "ownership"} or has_corporate_source)
               and not reid.check(target, {"text": value})[1]]
    return {"body": body, "profile": profile, "metrics": metrics, "years": by_year,
            "pending_documents": any(doc.id not in usable for doc in target.documents)}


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
    if doc.kind == documents.AUTO_KIND:
        return "unclassified", 0
    if doc.kind in documents.PROFILE_SOURCE_KINDS:
        return "reference", 0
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
