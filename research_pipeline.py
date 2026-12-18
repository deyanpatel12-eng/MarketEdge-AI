
import json
import hashlib
import os
import threading
import tempfile
import time
from functools import wraps
from pathlib import Path
from datetime import datetime, timezone

from ai_engine import prepare_research
from economic_analysis import analyse_economics
from cross_asset_analysis import analyse_cross_assets
from critical_analysis import analyse_critically
from quality_control import evaluate_research, QC_VERSION
from final_briefing import generate_final_briefing, REPORT_FORMATS

# ==========================================
# CHECKPOINT CONFIGURATION
# ==========================================

CHECKPOINT_DIR = (
    Path(__file__).resolve().parent / "checkpoints"
)

PIPELINE_VERSION = "1.0"
MAX_CHECKPOINT_AGE_HOURS = 24
REVISION_VERSION = QC_VERSION + ":validation-1"


# ==========================================
# RESEARCH IDENTIFICATION
# ==========================================

def create_research_id(event, asset_classes, horizons):

    configuration = {
        "event": event,
        "asset_classes": asset_classes,
        "horizons": horizons,
        "pipeline_version": PIPELINE_VERSION
    }

    encoded = json.dumps(
        configuration,
        sort_keys=True,
        ensure_ascii=False
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


# ==========================================
# CHECKPOINT MANAGEMENT
# ==========================================

def save_checkpoint(research_id, result):

    CHECKPOINT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = CHECKPOINT_DIR / f"{research_id}.json"
    temporary_path = None

    result["updated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CHECKPOINT_DIR, suffix=".tmp", delete=False) as file:
            temporary_path = Path(file.name)
            json.dump(result, file, indent=2, ensure_ascii=False)
        for attempt in range(5):
            try:
                os.replace(temporary_path, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.25 * (attempt + 1))
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def load_checkpoint(research_id):

    path = CHECKPOINT_DIR / f"{research_id}.json"

    if not path.exists():
        return None

    try:

        with path.open(
            "r", encoding="utf-8"
        ) as file:

            result = json.load(file)

        if result.get("research_id") != research_id:
            return None

        if result.get("pipeline_version") != PIPELINE_VERSION:
            return None

        updated = datetime.fromisoformat(
            result["updated_at"]
        )

        age = (
            datetime.now(timezone.utc) - updated
        ).total_seconds() / 3600

        if age < 0 or age > MAX_CHECKPOINT_AGE_HOURS:
            print("[Pipeline] Checkpoint expired.")
            return None

        return result

    except (OSError, ValueError, KeyError, TypeError):

        print("[Pipeline] Invalid checkpoint ignored.")
        return None


# ==========================================
# CENTRAL RESEARCH PIPELINE
# ==========================================

_execution_lock = threading.Lock()


def single_execution(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        if not _execution_lock.acquire(blocking=False):
            raise RuntimeError("Research already running. Wait for it to finish.")
        try:
            return function(*args, **kwargs)
        finally:
            _execution_lock.release()
    return guarded


@single_execution
def run_research_pipeline(
    event,
    asset_classes=None,
    horizons=None,
    resume=True,
    report_format="60-Second Trading Desk Briefing",
    progress=None
):

    if not isinstance(event, str) or not event.strip():
        raise ValueError("Financial event cannot be empty.")

    if report_format not in REPORT_FORMATS:
        raise ValueError("Invalid report format.")

    all_assets = ["Foreign Exchange", "Government Bonds", "Equities", "Energy", "Precious Metals", "Corporate Credit"]
    original_assets = asset_classes
    if asset_classes is not None and set(asset_classes) == set(all_assets):
        asset_classes = None
    research_id = create_research_id(
        event,
        asset_classes,
        horizons
    )

    result = (
        load_checkpoint(research_id)
        if resume else None
    )

    if result is None and resume and original_assets is not None and asset_classes is None:
        old_id = create_research_id(event, original_assets, horizons)
        result = load_checkpoint(old_id)
        if result is not None:
            result["research_id"] = research_id

    if result is None:

        result = {
            "research_id": research_id,
            "pipeline_version": PIPELINE_VERSION,
            "event": event,
            "status": "In progress",
            "completed_stages": [],
            "created_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        print("[Pipeline] Starting new research.")

    else:

        print("[Pipeline] Resuming saved research.")
        print(
            "[Pipeline] Completed stages:",
            result["completed_stages"]
        )

    result["status"] = "In progress"
    result.pop("error", None)
    result.pop("failed_stage", None)
    result.pop("stage_7", None)
    result["completed_stages"] = [
        key for key in result["completed_stages"] if key != "stage_7"
    ]

    # Reassess old quality results without discarding upstream research.
    if result.get("stage_6", {}).get("qc_version") != QC_VERSION:
        result.pop("stage_6", None)
        result["completed_stages"] = [key for key in result["completed_stages"] if key != "stage_6"]

    stages = [
        (
            "research",
            "Stages 1 and 2 - Extraction and Verification",
            lambda: prepare_research(event)
        ),
        (
            "stage_3",
            "Stage 3 - Economic Analysis",
            lambda: analyse_economics(
                result["research"]
            )
        ),
        (
            "stage_4",
            "Stage 4 - Cross-Asset Analysis",
            lambda: analyse_cross_assets(
                result["research"],
                result["stage_3"],
                asset_classes,
                horizons
            )
        ),
        (
            "stage_5",
            "Stage 5 - Critical Analysis",
            lambda: analyse_critically(
                result["research"],
                result["stage_3"],
                result["stage_4"]
            )
        ),
        (
            "stage_6",
            "Stage 6 - Quality Control",
            lambda: evaluate_research(
                result["research"],
                result["stage_3"],
                result["stage_4"],
                result["stage_5"],
                asset_classes=asset_classes,
                horizons=horizons
            )
        )
    ]

    for index, (key, name, execute) in enumerate(stages):
        if progress is not None:
            progress(index, name)

        try:

            if (
                key in result["completed_stages"]
                and key in result
            ):

                print(f"[Pipeline] Reusing {name}.")

            else:

                print(f"[Pipeline] Running {name}.")

                result[key] = execute()

            output = result[key]

            blocked = (
                output.get("analysis_gate") == "Blocked"
                if key == "research"
                else output.get("status") != "Completed"
            )

            if blocked:

                result["status"] = "Blocked"
                result["failed_stage"] = key

                save_checkpoint(research_id, result)

                print(f"[Pipeline] Blocked at {name}.")

                return result

            if key not in result["completed_stages"]:
                result["completed_stages"].append(key)

            save_checkpoint(research_id, result)

            print(f"[Pipeline] Saved {name}.")

        except Exception as error:

            result["status"] = "Interrupted"
            result["failed_stage"] = key
            result["error"] = str(error)

            save_checkpoint(research_id, result)

            print(f"[Pipeline] Interrupted at {name}.")
            print(f"[Pipeline] Error: {error}")
            print("[Pipeline] Completed work saved.")

            return result

    # One bounded revision per checkpoint and QC version. Keep the original
    # chain intact until a complete candidate passes reassessment.
    qc = result["stage_6"]
    if (qc.get("release_decision") in {"Revise", "Withhold"}
            and result.get("revision_attempted_version") != REVISION_VERSION):
        previous_candidate = result.get("revision_audit", {}).get("candidate")
        result["revision_attempted_version"] = REVISION_VERSION
        result["revision_audit"] = {"original_score": qc.get("total_score"),
                                    "original_decision": qc.get("release_decision"),
                                    "status": "Started"}
        save_checkpoint(research_id, result)
        try:
            import copy
            original = copy.deepcopy(result["research"])
            review = qc["quality_control"]
            # Evidence excerpts remain in the saved QC audit, not repeated in every prompt.
            # Original research and newly generated upstream analysis are still supplied.
            notes = {"required_revisions": list(dict.fromkeys(review.get("required_revisions", []))),
                     "critical_flag_explanations": list(dict.fromkeys(review.get("critical_flag_explanations", [])))}
            common = "Use only verified claims as evidence; qualify uncertain policy and FX outcomes. Do not invent numerical estimates, including supply loss inferred from price changes. Distinguish alternative scenarios from contradictions."
            def stage_notes(keywords):
                return {"rules": common, **{key: [item for item in values if any(word in item.casefold() for word in keywords)] for key, values in notes.items()}}
            economic_notes = stage_notes(("macro", "inflation", "growth", "policy", "central bank", "certainty", "supply", "demand"))
            asset_notes = stage_notes(("fx", "currency", "currencies", "usd", "cad", "aud", "asset", "market", "energy", "oil", "gas", "evidence", "horizon"))
            critical_notes = stage_notes(("scenario", "alternative", "risk", "confidence", "contradiction", "consistency", "certainty", "invalidation"))
            print("[Pipeline] Running one controlled analytical revision.", flush=True)
            if previous_candidate and all(previous_candidate.get(k, {}).get("status") == "Completed" for k in ("stage_3", "stage_4", "stage_5")):
                print("[Pipeline] Reassessing saved revision under new QC version.", flush=True)
                a, b, c = (previous_candidate[k] for k in ("stage_3", "stage_4", "stage_5"))
            else:
                a = analyse_economics(original, revision_notes=economic_notes)
                b = analyse_cross_assets(original, a, asset_classes, horizons, revision_notes=asset_notes)
                c = analyse_critically(original, a, b, revision_notes=critical_notes)
            if any(x.get("status") != "Completed" for x in (a,b,c)):
                raise RuntimeError("Revision blocked by analytical safeguards.")
            # Keep rejected candidates for local audit, never feed them to Stage 7.
            result["revision_audit"]["candidate"] = {"stage_3": a, "stage_4": b, "stage_5": c}
            save_checkpoint(research_id, result)
            q = evaluate_research(original, a,b,c, asset_classes=asset_classes, horizons=horizons)
            result["revision_audit"]["candidate"]["stage_6"] = q
            result["revision_audit"].update(candidate_score=q.get("total_score"), candidate_decision=q.get("release_decision"))
            if q.get("status") == "Completed" and q.get("release_decision") == "Pass":
                result.update(stage_3=a, stage_4=b, stage_5=c, stage_6=q)
                result["revision_audit"]["status"] = "Accepted"
            else:
                result["revision_audit"]["status"] = "Not released; original retained"
        except Exception as error:
            result["revision_audit"]["status"] = "Interrupted; original retained"
            result["revision_audit"]["error"] = type(error).__name__
            print(f"[Pipeline] Revision interrupted: {type(error).__name__}", flush=True)
        save_checkpoint(research_id, result)

    # Stage 7 is regenerated locally for the requested format.
    # It is not cached as an analytical stage.
    try:
        if progress is not None:
            progress(5, "Stage 7 - Final Briefing")
        print("[Pipeline] Running Stage 7 - Final Briefing.")
        result["stage_7"] = generate_final_briefing(
            result["research"], result["stage_3"],
            result["stage_4"], result["stage_5"],
            result["stage_6"], report_format
        )
        if result["stage_7"].get("status") != "Completed":
            result["status"] = "Blocked"
            result["failed_stage"] = "stage_7"
            save_checkpoint(research_id, result)
            return result
    except Exception as error:
        result["status"] = "Interrupted"
        result["failed_stage"] = "stage_7"
        result["error"] = str(error)
        save_checkpoint(research_id, result)
        print(f"[Pipeline] Final Briefing interrupted: {error}")
        return result

    result["status"] = "Completed"

    save_checkpoint(research_id, result)

    print("[Pipeline] Research completed successfully.")

    return result
