import io
import os
import math
import tempfile
from typing import Dict, Any, List

import cv2
import numpy as np
from PIL import Image

from models.model_manager import model_manager
from services.artifact_engine import analyze_digital_artifacts
from services.vision_judge import analyze_video_grid_with_vision_llm


def _build_contact_sheet(rgb_frames: List[np.ndarray]) -> bytes:
    """Builds a 2x2 JPEG contact sheet from up to 4 RGB keyframes for Vision LLM inspection."""
    selected = rgb_frames[:4]
    while len(selected) < 4:
        selected.append(selected[-1])

    tile_w, tile_h = 384, 384
    canvas = Image.new("RGB", (tile_w * 2, tile_h * 2), (0, 0, 0))
    positions = [(0, 0), (tile_w, 0), (0, tile_h), (tile_w, tile_h)]

    for frame_rgb, pos in zip(selected, positions):
        pil_f = Image.fromarray(frame_rgb)
        pil_f.thumbnail((tile_w, tile_h))
        tile = Image.new("RGB", (tile_w, tile_h), (0, 0, 0))
        offset_x = (tile_w - pil_f.width) // 2
        offset_y = (tile_h - pil_f.height) // 2
        tile.paste(pil_f, (offset_x, offset_y))
        canvas.paste(tile, pos)

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def analyze_video_authenticity(video_bytes: bytes) -> Dict[str, Any]:
    """
    Multi-layer Video Deepfake & AI-Generation Forensics Engine:
    1. Samples evenly spaced keyframes across the video stream
    2. Inspects spatial artifacts (ELA + 2D FFT + Laplacian noise) & spectral features per keyframe
    3. Measures temporal face bounding-box aspect ratio jitter (morphing detection)
    4. Runs primary CV vision model on representative keyframes
    5. Runs Multimodal Vision LLM on a 2x2 sequential keyframe contact sheet
    """
    print(f"--- Starting Video Forensics Analysis ({len(video_bytes)} bytes) ---")

    temp_fd, temp_path = tempfile.mkstemp(suffix=".mp4")
    try:
        with os.fdopen(temp_fd, "wb") as f:
            f.write(video_bytes)

        cap = cv2.VideoCapture(temp_path)
        if not cap.isOpened():
            raise ValueError("Could not decode video file format.")

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frames_to_sample = 6
        frame_interval = max(1, total_frames // frames_to_sample) if total_frames > 0 else 1

        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        if not os.path.exists(cascade_path):
            cascade_path = os.path.join(os.path.dirname(__file__), "haarcascade_frontalface_default.xml")
        face_cascade = cv2.CascadeClassifier(cascade_path)

        rgb_frames: List[np.ndarray] = []
        face_ratios: List[float] = []
        face_frames_found = 0

        for i in range(frames_to_sample):
            if total_frames > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, min(total_frames - 1, i * frame_interval))
            ret, frame = cap.read()
            if not ret:
                break

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb_frames.append(rgb)

            if not face_cascade.empty():
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
                if len(faces) > 0:
                    face_frames_found += 1
                    for (_x, _y, w, h) in faces:
                        if h > 0:
                            face_ratios.append(w / h)

        cap.release()

        if not rgb_frames:
            raise ValueError("No readable video frames found in stream.")

        # 1. Per-keyframe spatial artifact & spectral evaluation (up to 3 evenly spaced keyframes)
        eval_indices = sorted(set([0, len(rgb_frames) // 2, len(rgb_frames) - 1]))
        artifact_scores: List[float] = []
        spectral_scores: List[float] = []
        cv_scores: List[float] = []
        frame_artifacts_notes: List[str] = []

        for idx in eval_indices:
            np_f = rgb_frames[idx]
            pil_f = Image.fromarray(np_f)
            art_res = analyze_digital_artifacts(pil_f, np_f)
            artifact_scores.append(art_res["artifact_ai_score"])
            if idx == eval_indices[0]:
                frame_artifacts_notes.extend(art_res.get("detected_artifacts", []))

            if "pytorch_spectral" in model_manager.registry:
                try:
                    spec_res = model_manager.registry["pytorch_spectral"].analyze(pil_f, np_f)
                    spectral_scores.append(float(spec_res["ai_model_probability"]))
                except Exception:
                    pass

        # Run primary CV vision model on center frame
        center_np = rgb_frames[len(rgb_frames) // 2]
        center_pil = Image.fromarray(center_np)
        try:
            cv_res = model_manager.analyze(center_pil, center_np)
            cv_scores.append(float(cv_res["ai_model_probability"]))
            cv_model_name = cv_res.get("model_name", "PyTorch Vision Engine")
        except Exception:
            cv_model_name = "Local Spatial-Spectral Engine"

        avg_artifact = float(np.mean(artifact_scores)) if artifact_scores else 50.0
        avg_spectral = float(np.mean(spectral_scores)) if spectral_scores else avg_artifact
        avg_cv = float(np.mean(cv_scores)) if cv_scores else avg_spectral

        # 2. Temporal frame-to-frame motion smoothness / flicker check
        temporal_diff_scores: List[float] = []
        for i in range(1, len(rgb_frames)):
            prev_gray = cv2.cvtColor(rgb_frames[i - 1], cv2.COLOR_RGB2GRAY).astype(np.float32)
            curr_gray = cv2.cvtColor(rgb_frames[i], cv2.COLOR_RGB2GRAY).astype(np.float32)
            if prev_gray.shape == curr_gray.shape:
                temporal_diff_scores.append(float(np.mean(np.abs(curr_gray - prev_gray))))
        mean_temporal_diff = float(np.mean(temporal_diff_scores)) if temporal_diff_scores else 10.0

        # 3. Face morphing / aspect-ratio stability analysis
        morph_prob = 0.0
        face_notes: List[str] = []
        if face_frames_found == 0:
            face_notes.append("No faces detected in sampled keyframes; relying on spatial/temporal & Vision AI forensics")
        else:
            avg_ratio = sum(face_ratios) / len(face_ratios)
            variance = sum((x - avg_ratio) ** 2 for x in face_ratios) / len(face_ratios)
            std_dev = math.sqrt(variance) if len(face_ratios) > 1 else 0.0
            tracking_drops = len(rgb_frames) - face_frames_found

            if std_dev >= 0.15 or (face_frames_found >= 2 and tracking_drops >= 3):
                morph_prob = round(min(92.0, 62.0 + (std_dev * 80.0)), 1)
                face_notes.append(f"Unstable face landmark aspect-ratio variance ({round(std_dev, 3)})")
                face_notes.append("Potential facial boundary morphing or tracking dropout")
            else:
                morph_prob = round(min(18.0, 4.0 + (std_dev * 40.0)), 1)
                face_notes.append(f"Consistent face bounding-box geometry across {face_frames_found}/{len(rgb_frames)} keyframes")

        # 4. Multimodal Vision LLM inspection on 2x2 sequential contact sheet
        grid_indices = np.linspace(0, len(rgb_frames) - 1, num=min(4, len(rgb_frames)), dtype=int)
        grid_frames = [rgb_frames[int(i)] for i in grid_indices]
        contact_sheet_bytes = _build_contact_sheet(grid_frames)
        vision_res = analyze_video_grid_with_vision_llm(contact_sheet_bytes)

        # 5. Synthesize final AI & Morph probabilities
        effective_signal = max(avg_cv, avg_spectral) if avg_spectral >= 60.0 and avg_cv < 45.0 else avg_cv

        if vision_res is not None:
            v_ai = float(vision_res["ai_score"])
            v_morph = float(vision_res.get("morph_score", 0.0))
            morph_prob = round(max(morph_prob, v_morph), 1)
            ai_prob = (0.60 * v_ai) + (0.20 * avg_spectral) + (0.20 * avg_artifact)
            if v_ai >= 75.0:
                ai_prob = max(ai_prob, 0.85 * v_ai)
            elif avg_spectral >= 70.0 and avg_artifact >= 70.0:
                local_vid = (0.45 * avg_spectral) + (0.35 * avg_artifact) + (0.20 * effective_signal)
                ai_prob = max(ai_prob, local_vid)
            elif v_ai <= 20.0 and avg_spectral < 45.0 and avg_artifact < 50.0:
                ai_prob = min(ai_prob, max(v_ai, 18.0))
            provider_used = f"{vision_res['provider_used']} + {cv_model_name}"
            engine_status = "Active Multimodal Video Forensics"
        else:
            ai_prob = (0.45 * avg_spectral) + (0.35 * avg_artifact) + (0.20 * effective_signal)
            if morph_prob >= 65.0:
                ai_prob = max(ai_prob, 0.65 * morph_prob)
            provider_used = f"Video Spatial-Spectral Engine ({cv_model_name})"
            engine_status = "Active Local Video Pipeline"

        ai_prob = round(float(np.clip(ai_prob, 1.0, 99.0)), 1)
        morph_prob = round(float(np.clip(morph_prob, 0.0, 99.0)), 1)
        human_prob = round(max(0.0, 100.0 - max(ai_prob, morph_prob)), 1)
        is_ai = max(ai_prob, morph_prob) >= 50.0

        artifacts: List[str] = []
        if vision_res and vision_res.get("observations"):
            artifacts.extend(vision_res["observations"])
        artifacts.extend(face_notes)
        artifacts.extend(frame_artifacts_notes[:3])
        if mean_temporal_diff < 1.5:
            artifacts.append("Low inter-frame pixel delta (static/over-smoothed temporal synthesis)")

        # Deduplicate preserving order
        unique_artifacts: List[str] = []
        for item in artifacts:
            if item not in unique_artifacts:
                unique_artifacts.append(item)

        if vision_res and vision_res.get("reasoning"):
            explanation = f"Video Forensics Engine ({provider_used}): {vision_res['reasoning']}"
        elif is_ai:
            explanation = (
                f"Video Forensics Engine ({provider_used}): Sampled keyframes exhibit synthetic generation or "
                f"temporal morphing signatures (AI: {ai_prob}%, Morph: {morph_prob}%)."
            )
        else:
            explanation = (
                f"Video Forensics Engine ({provider_used}): Keyframes maintain consistent real-world optical "
                f"sensor variance and coherent temporal geometry (Human: {human_prob}%)."
            )

        if max(ai_prob, morph_prob) >= 75.0 or human_prob >= 75.0:
            confidence = "High"
        elif max(ai_prob, morph_prob) >= 45.0:
            confidence = "Medium"
        else:
            confidence = "Medium"

        return {
            "aiProbability": ai_prob,
            "morphProbability": morph_prob,
            "humanProbability": human_prob,
            "isNatural": not is_ai,
            "confidence": confidence,
            "explanation": explanation,
            "detectedArtifacts": unique_artifacts[:6],
            "provider_used": provider_used,
            "engine_status": engine_status,
            "metrics": {
                "frame_artifact_score": round(avg_artifact, 1),
                "frame_spectral_score": round(avg_spectral, 1),
                "frame_cv_score": round(avg_cv, 1),
                "vision_llm_score": vision_res["ai_score"] if vision_res else None,
                "temporal_pixel_delta": round(mean_temporal_diff, 2),
                "sampled_frames": len(rgb_frames),
            },
        }

    except Exception as e:
        print(f"[Video Analysis] Exception: {e}")
        return {
            "aiProbability": 50.0,
            "humanProbability": 50.0,
            "morphProbability": 0.0,
            "isNatural": True,
            "confidence": "Low",
            "explanation": f"Video analysis encountered an error and used baseline fallback: {str(e)}",
            "detectedArtifacts": ["Video decoding error"],
            "provider_used": "Local Video Fallback Engine",
            "engine_status": "Backup Engine",
        }
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
