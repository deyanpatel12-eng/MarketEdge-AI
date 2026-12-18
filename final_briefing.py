
from datetime import datetime, timezone

from quality_control import determine_release_status


# ==========================================
# FINAL BRIEFING CONFIGURATION
# ==========================================

REPORT_FORMATS = [
    "60-Second Trading Desk Briefing",
    "Institutional Research Report"
]


# ==========================================
# STAGE 7: FINAL BRIEFING
# ==========================================

def generate_final_briefing(
    research,
    economic_result,
    cross_asset_result,
    critical_result,
    quality_result,
    report_format="60-Second Trading Desk Briefing"
):

    if report_format not in REPORT_FORMATS:
        raise ValueError("Invalid report format.")

    verification = research["verification"]

    if (
        research.get("analysis_gate") != "Conditional only"
        or verification["verification_status"]
        in {"Incorrect", "Conflicting"}
        or any(
            claim["status"] in {"Incorrect", "Conflicting"}
            for claim in verification["claims"]
        )
        or any(
            stage.get("status") != "Completed"
            for stage in [
                economic_result,
                cross_asset_result,
                critical_result,
                quality_result
            ]
        )
    ):
        return {
            "status": "Blocked",
            "release_status": "Withheld",
            "reason": "Previous analytical stages failed.",
            "briefing": None
        }

    qc = quality_result["quality_control"]

    decision = determine_release_status(
        qc["scores"],
        qc["critical_flags"]
    )

    # Never upgrade the authoritative Stage 6 decision.
    restrictions = list(quality_result.get("coverage_issues", []))
    if quality_result.get("full_chain_reviewed") is not True:
        restrictions.append("Complete a full-chain review before release.")
    if quality_result.get("release_decision") != "Pass":
        restrictions.append("Stage 6 has not authorised release.")
    if qc.get("required_revisions"):
        restrictions.append("Resolve outstanding required revisions.")
    if restrictions and decision["release_decision"] == "Pass":
        decision["release_decision"] = "Revise"
    if quality_result.get("release_decision") == "Withhold":
        decision["release_decision"] = "Withhold"

    metadata = {
        "report_format": report_format,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "verification_status": verification[
            "verification_status"
        ],
        "analysis_mode": "Conditional",
        "quality_score": decision["total_score"],
        "release_decision": decision["release_decision"],
        "active_critical_flags": decision[
            "active_critical_flags"
        ],
        "evaluation_type": "AI-assisted quality assessment"
    }

    # ======================================
    # ENFORCE QUALITY CONTROL
    # ======================================

    if decision["release_decision"] != "Pass":

        return {
            "status": "Completed",
            "release_status": "Restricted",
            **metadata,
            "briefing": {
                "notice": (
                    "Research has not met the required "
                    "release standard. Analytical conclusions "
                    "are withheld pending revision."
                ),
                "required_revisions": list(dict.fromkeys(qc["required_revisions"] + restrictions)),
                "critical_flag_explanations": qc[
                    "critical_flag_explanations"
                ],
                "evaluation_limitations": qc[
                    "evaluation_limitations"
                ]
            }
        }

    economic = economic_result["economic_analysis"]
    cross_asset = cross_asset_result["cross_asset_analysis"]
    critical = critical_result["critical_analysis"]

    # ======================================
    # VERIFIED SOURCE REFERENCES
    # ======================================

    references = []

    for claim in verification["claims"]:

        citation = claim.get("citation")

        if (
            claim.get("status") == "Verified"
            and isinstance(citation, dict)
            and citation.get("url")
        ):

            references.append({
                "claim": claim.get("claim"),
                "url": citation["url"],
                "publication_date": citation.get(
                    "publication_date"
                ),
                "quote": citation.get("quote")
            })

    # ======================================
    # COMMON REPORT CONTENT
    # ======================================

    common = {
        "event_summary": critical["event_summary"],
        "verification_notice": (
            "This research is conditional. Unverified "
            "or hypothetical claims must not be treated "
            "as established facts."
        ),
        "verified_claims": research.get(
            "verified_claims", []
        ),
        "overall_confidence": critical[
            "overall_confidence"
        ],
        "confidence_reason": critical[
            "confidence_reason"
        ],
        "sources": references,
        "quality_control_scores": qc["scores"],
        "evaluation_limitations": qc[
            "evaluation_limitations"
        ]
    }

    # ======================================
    # TRADING DESK BRIEFING
    # ======================================

    if report_format == "60-Second Trading Desk Briefing":

        briefing = {
            **common,
            "market_development": critical[
                "event_summary"
            ],
            "economic_assessment": economic["macroeconomic_implications"],
            "asset_assessments": cross_asset["asset_assessments"],
            "scenario_analysis": critical["scenarios"],
            "cross_asset_outlook": cross_asset[
                "overall_assessment"
            ],
            "key_risks": critical[
                "key_tail_risks"
            ],
            "missing_information": critical[
                "missing_evidence"
            ],
            "analytical_cautions": critical[
                "conclusions_to_revise"
            ],
            "overall_assessment": critical[
                "critical_assessment"
            ]
        }

    # ======================================
    # INSTITUTIONAL RESEARCH REPORT
    # ======================================

    else:

        briefing = {
            **common,
            "economic_analysis": economic,
            "cross_asset_analysis": cross_asset,
            "critical_analysis": critical,
            "scenario_analysis": critical["scenarios"],
            "quality_control": qc
        }

    return {
        "status": "Completed",
        "release_status": "Conditional",
        **metadata,
        "briefing": briefing
    }
