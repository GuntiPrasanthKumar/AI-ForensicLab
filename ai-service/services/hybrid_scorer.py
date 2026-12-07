import numpy as np
from typing import Dict, Any, Optional


def compute_hybrid_score(
    model_score: float,
    artifact_score: float,
    metadata_score: float,
    is_camera_authentic: bool,
    has_ai_signature: bool,
    vision_score: Optional[float] = None,
    spectral_score: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes weighted hybrid confidence scoring across CV model, spatial-spectral engine,
    digital artifacts, metadata, and multimodal Vision LLM judge (when available).
    """
    # Prevent a face-deepfake-only ViT from suppressing non-face synthetic detections
    effective_model_score = float(model_score)
    if spectral_score is not None and spectral_score >= 60.0 and effective_model_score < 45.0:
        effective_model_score = max(effective_model_score, 0.85 * float(spectral_score))

    if vision_score is not None:
        if vision_score >= 65.0 and effective_model_score < 50.0:
            effective_model_score = max(effective_model_score, 0.75 * float(vision_score))
        weighted_ai_prob = (
            (0.50 * float(vision_score))
            + (0.20 * effective_model_score)
            + (0.15 * float(artifact_score))
            + (0.15 * float(metadata_score))
        )
        # Do not let neutral metadata (50.0) dilute strong Vision LLM AI consensus
        if vision_score >= 75.0 and not is_camera_authentic:
            weighted_ai_prob = max(weighted_ai_prob, 0.85 * float(vision_score))
        elif spectral_score is not None and spectral_score >= 70.0 and artifact_score >= 70.0 and not is_camera_authentic:
            local_consensus = (0.55 * effective_model_score) + (0.25 * float(artifact_score)) + (0.20 * float(metadata_score))
            weighted_ai_prob = max(weighted_ai_prob, local_consensus)
        elif vision_score <= 20.0 and effective_model_score < 40.0 and artifact_score < 50.0:
            weighted_ai_prob = min(weighted_ai_prob, max(float(vision_score), 18.0))
    else:
        weighted_ai_prob = (
            (0.55 * effective_model_score)
            + (0.25 * float(artifact_score))
            + (0.20 * float(metadata_score))
        )

    # Hard override rules for definitive evidence
    if has_ai_signature:
        final_ai_prob = max(96.0, weighted_ai_prob)
        override_reason = "Definitive AI Generator Signature Tag Present"
    elif (
        is_camera_authentic
        and effective_model_score < 35.0
        and artifact_score < 60.0
        and (vision_score is None or vision_score < 55.0)
    ):
        final_ai_prob = min(8.5, weighted_ai_prob)
        override_reason = "Authentic Camera Hardware Optics Confirmed"
    else:
        final_ai_prob = weighted_ai_prob
        override_reason = None

    final_ai_prob = round(float(np.clip(final_ai_prob, 0.5, 99.5)), 1)
    human_prob = round(float(max(0.0, 100.0 - final_ai_prob)), 1)

    signals = [effective_model_score, float(artifact_score)]
    if vision_score is not None:
        signals.append(float(vision_score))
    if metadata_score != 50.0:
        signals.append(float(metadata_score))

    signal_std = float(np.std(signals))

    if has_ai_signature or (is_camera_authentic and final_ai_prob < 15.0):
        confidence = "High"
    elif vision_score is not None and (vision_score >= 80.0 or vision_score <= 15.0) and signal_std < 24.0:
        confidence = "High"
    elif signal_std < 18.0:
        confidence = "High"
    elif signal_std < 32.0:
        confidence = "Medium"
    else:
        confidence = "Low"

    if final_ai_prob >= 75.0:
        risk_level = "High Risk (AI-Generated)"
    elif final_ai_prob >= 40.0:
        risk_level = "Medium Risk (Potentially Manipulated)"
    else:
        risk_level = "Low Risk (Authentic Photograph)"

    return {
        "aiProbability": final_ai_prob,
        "humanProbability": human_prob,
        "morphProbability": 0.0,
        "confidence": confidence,
        "risk_level": risk_level,
        "signal_std": round(signal_std, 2),
        "weights": {
            "vision_weight": 0.50 if vision_score is not None else 0.0,
            "model_weight": 0.20 if vision_score is not None else 0.55,
            "artifact_weight": 0.15 if vision_score is not None else 0.25,
            "metadata_weight": 0.15 if vision_score is not None else 0.20,
        },
        "override_applied": override_reason,
    }
