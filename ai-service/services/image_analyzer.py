import time
from typing import Dict, Any

from models.model_manager import model_manager
from services.image_preprocessor import preprocess_image
from services.cv_model_engine import run_cv_model_inference
from services.metadata_engine import analyze_metadata
from services.artifact_engine import analyze_digital_artifacts
from services.hybrid_scorer import compute_hybrid_score
from services.explainability_engine import generate_explainability_report
from services.vision_judge import analyze_image_with_vision_llm


def analyze_image_authenticity(image_bytes: bytes) -> Dict[str, Any]:
    """
    Main entry point for AI Image Forensics Analysis.
    Executes complete multi-layer computer vision & multimodal LLM pipeline:
    1. Preprocessing & Integrity Check
    2. Deep Learning Vision Model Inference + Spatial-Spectral Engine
    3. EXIF, PNG Chunks & C2PA/IPTC AI Signature Inspection
    4. Digital Artifact Signal Processing (ELA + 2D FFT + Laplacian Noise)
    5. Multimodal Vision AI Judge (Gemini / OpenAI) when configured
    6. Hybrid Scoring & Explainability Report
    """
    t0 = time.time()
    print(f"\n=======================================================")
    print(f"[Forensic Engine] Starting Image Analysis ({len(image_bytes)} bytes)")
    print(f"=======================================================")

    try:
        # Step 1: Preprocessing & Color Space Conversion
        prep = preprocess_image(image_bytes)
        pil_img = prep["pil_image"]
        np_img = prep["np_image"]
        raw_img = prep.get("raw_img_ref", pil_img)

        # Step 2: Deep Learning Vision Model + Spatial-Spectral Inference
        cv_res = run_cv_model_inference(pil_img, np_img)
        spectral_score = None
        if cv_res.get("model_key_used") != "pytorch_spectral" and "pytorch_spectral" in model_manager.registry:
            try:
                spec_res = model_manager.registry["pytorch_spectral"].analyze(pil_img, np_img)
                spectral_score = spec_res.get("ai_model_probability")
            except Exception as spec_err:
                print(f"[Forensic Engine] Auxiliary spectral check warning: {spec_err}")
        else:
            spectral_score = cv_res.get("ai_model_probability")

        # Step 3: Metadata & EXIF Analysis (use unstripped original PIL image)
        meta_res = analyze_metadata(raw_img, image_bytes)

        # Step 4: Digital Image Artifact Analysis (ELA + FFT)
        art_res = analyze_digital_artifacts(pil_img, np_img)

        # Step 5: Multimodal Vision AI Judge (skip if deterministic metadata signature already found)
        vision_res = None
        if not meta_res["has_ai_signature"]:
            vision_res = analyze_image_with_vision_llm(image_bytes)

        vision_score = vision_res["ai_score"] if vision_res else None

        # Step 6: Hybrid Confidence Scoring Engine
        scoring = compute_hybrid_score(
            model_score=cv_res["ai_model_probability"],
            artifact_score=art_res["artifact_ai_score"],
            metadata_score=meta_res["metadata_ai_score"],
            is_camera_authentic=meta_res["is_camera_authentic"],
            has_ai_signature=meta_res["has_ai_signature"],
            vision_score=vision_score,
            spectral_score=spectral_score,
        )

        # Step 7: Explainability & Heatmap Report
        report = generate_explainability_report(scoring, meta_res, art_res, cv_res, vision_result=vision_res)

        elapsed = round(time.time() - t0, 3)
        print(f"[Forensic Engine] Completed in {elapsed}s | Result: {scoring['aiProbability']}% AI ({scoring['risk_level']})")

        provider_name = cv_res.get("model_name", "PyTorch Hybrid Vision Engine")
        if vision_res and vision_res.get("provider_used"):
            provider_name = f"{vision_res['provider_used']} + {provider_name}"

        response = {
            "aiProbability": scoring["aiProbability"],
            "humanProbability": scoring["humanProbability"],
            "morphProbability": scoring["morphProbability"],
            "confidence": scoring["confidence"],
            "risk_level": scoring["risk_level"],
            "explanation": report["explanation"],
            "reasons": report["reasons"],
            "detectedArtifacts": report["detectedArtifacts"],
            "heatmap_base64": report.get("heatmap_base64"),
            "provider_used": provider_name,
            "engine_status": "Active Multimodal Vision Pipeline" if vision_res else "Active Computer Vision Pipeline",
            "is_cached": False,
            "metrics": {
                "model_score": cv_res["ai_model_probability"],
                "spectral_score": spectral_score,
                "vision_llm_score": vision_score,
                "artifact_score": art_res["artifact_ai_score"],
                "metadata_score": meta_res["metadata_ai_score"],
                "file_width": prep["width"],
                "file_height": prep["height"],
                "file_format": prep["format"],
                "processing_time_sec": elapsed,
                **art_res.get("artifact_metrics", {})
            },
            "metadata_summary": meta_res.get("metadata_summary", {})
        }

        return response

    except Exception as e:
        print(f"[Forensic Engine Error] Pipeline failed: {e}")
        return _fallback_error_response(image_bytes, str(e))


def _fallback_error_response(image_bytes: bytes, err_msg: str) -> Dict[str, Any]:
    """Graceful error fallback returning dynamic basic container properties."""
    return {
        "aiProbability": 50.0,
        "humanProbability": 50.0,
        "morphProbability": 0.0,
        "confidence": "Low (Fail-safe)",
        "risk_level": "Uncertain",
        "explanation": f"Forensic vision pipeline encountered exception: {err_msg}",
        "reasons": ["Processing exception handled cleanly"],
        "detectedArtifacts": ["Standard file format"],
        "heatmap_base64": None,
        "provider_used": "PyTorch Fail-safe Engine",
        "engine_status": "Backup Mode Active",
        "is_cached": False,
        "metrics": {"error": err_msg}
    }
