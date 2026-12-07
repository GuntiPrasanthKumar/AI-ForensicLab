import os
import json
import re
from typing import Dict, Any, Optional, Tuple
from services.provider_manager import provider_manager


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Extracts a JSON object from an LLM response string safely."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", text).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def analyze_image_with_vision_llm(image_bytes: bytes) -> Optional[Dict[str, Any]]:
    """
    Evaluates an image using the configured multimodal Vision LLM (Gemini -> OpenAI).
    Returns a dict with ai_score, observations, reasoning, provider_used;
    or None if Vision LLM is disabled or all providers fail.
    """
    if os.getenv("DISABLE_VISION_LLM", "").strip() in ("1", "true", "yes"):
        return None

    prompt = (
        "You are an expert Digital Media Forensics Analyst. Carefully inspect this image to determine "
        "whether it is AI-generated/synthetic (e.g. Midjourney, DALL-E, ChatGPT/GPT-Image, Gemini/Imagen, "
        "Flux, Stable Diffusion, SDXL, Ideogram, deepfake, or CGI) OR an authentic real-world camera "
        "photograph / genuine screen capture.\n\n"
        "Look closely for:\n"
        "1. AI indicators: overly smooth/waxy skin or surfaces, hyper-idealized studio lighting, "
        "anatomical anomalies (hands, fingers, teeth, eyes, ears), garbled/warped background text or signs, "
        "impossible reflections/shadows, merged objects, repeating micro-textures, or painterly/plastic sheen.\n"
        "2. Real camera indicators: organic sensor grain/ISO noise, natural lens optical imperfections, "
        "consistent real-world physics/lighting, authentic candid composition, legible fine-print text.\n\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "ai_probability": <number 0 to 100, where 0=definitely real camera photo, 100=definitely AI-generated>,\n'
        '  "observations": [<2 to 4 short specific visual forensic bullet strings>],\n'
        '  "reasoning": "<1-2 concise sentences explaining the visual forensic verdict>"\n'
        "}"
    )

    try:
        raw_output, provider_used = provider_manager.generate_completion(prompt, image_bytes=image_bytes)
        parsed = _extract_json(raw_output)
        if parsed and "ai_probability" in parsed:
            score = float(parsed["ai_probability"])
            score = max(0.0, min(100.0, score))
            obs = parsed.get("observations") or []
            if not isinstance(obs, list):
                obs = [str(obs)]
            reasoning = str(parsed.get("reasoning", "")).strip()
            return {
                "ai_score": round(score, 1),
                "observations": [str(o) for o in obs[:4] if str(o).strip()],
                "reasoning": reasoning,
                "provider_used": provider_used,
            }

        # Fallback if model returned just a number
        nums = re.findall(r"\b\d+(?:\.\d+)?\b", raw_output or "")
        if nums:
            score = max(0.0, min(100.0, float(nums[0])))
            return {
                "ai_score": round(score, 1),
                "observations": [],
                "reasoning": "",
                "provider_used": provider_used,
            }
    except Exception as e:
        print(f"[VisionJudge] Image Vision LLM unavailable ({e}). Falling back to local CV/signal pipeline.")

    return None


def analyze_video_grid_with_vision_llm(grid_image_bytes: bytes) -> Optional[Dict[str, Any]]:
    """
    Evaluates a 2x2 contact sheet of sequential video keyframes using the multimodal Vision LLM.
    Returns a dict with ai_score, morph_score, observations, reasoning, provider_used; or None.
    """
    if os.getenv("DISABLE_VISION_LLM", "").strip() in ("1", "true", "yes"):
        return None

    prompt = (
        "You are an expert Deepfake & Synthetic Video Forensics Analyst. This image is a 2x2 grid of "
        "4 sequential keyframes extracted from a single video (top-left -> top-right -> bottom-left -> bottom-right).\n\n"
        "Determine whether this video is AI-generated/deepfaked (e.g. Sora, Veo, Runway Gen-3, Kling, Luma, "
        "Pika, Hailuo, Midjourney video, HeyGen avatar, or face-swap deepfake) OR a real camera recording.\n\n"
        "Look closely for:\n"
        "1. AI video / deepfake indicators: waxy/hyper-smooth skin, morphing/inconsistent facial features or "
        "clothing details between frames, impossible physics, warped hands/text, unnatural hyper-cinematic "
        "AI lighting, dreamlike/floating motion artifacts, or deepfake face-boundary blending.\n"
        "2. Real video indicators: natural camera grain, consistent geometry/details across all 4 frames, "
        "authentic lens optics and real-world lighting.\n\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "ai_probability": <number 0 to 100, likelihood video frames are AI-generated>,\n'
        '  "morph_probability": <number 0 to 100, likelihood of temporal morphing or face-swap distortion>,\n'
        '  "observations": [<2 to 4 short specific forensic bullet strings>],\n'
        '  "reasoning": "<1-2 concise sentences explaining the video forensic verdict>"\n'
        "}"
    )

    try:
        raw_output, provider_used = provider_manager.generate_completion(prompt, image_bytes=grid_image_bytes)
        parsed = _extract_json(raw_output)
        if parsed and "ai_probability" in parsed:
            ai_score = max(0.0, min(100.0, float(parsed["ai_probability"])))
            morph_score = max(0.0, min(100.0, float(parsed.get("morph_probability", 0.0))))
            obs = parsed.get("observations") or []
            if not isinstance(obs, list):
                obs = [str(obs)]
            reasoning = str(parsed.get("reasoning", "")).strip()
            return {
                "ai_score": round(ai_score, 1),
                "morph_score": round(morph_score, 1),
                "observations": [str(o) for o in obs[:4] if str(o).strip()],
                "reasoning": reasoning,
                "provider_used": provider_used,
            }
    except Exception as e:
        print(f"[VisionJudge] Video Vision LLM unavailable ({e}). Falling back to local video pipeline.")

    return None
