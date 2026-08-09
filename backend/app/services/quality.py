from __future__ import annotations

from statistics import mean
from typing import Any


def build_quality_report(result: dict[str, Any]) -> dict[str, Any]:
    frames = result.get("frames", {})
    used = int(frames.get("used", 0))
    detected = int(frames.get("detected", 0))
    rms = float(result.get("rms_reprojection_error", 999.0))
    coverages = [float(item.get("coverage", 0.0)) for item in frames.get("used_views", [])]
    average_coverage = mean(coverages) if coverages else 0.0
    max_coverage = max(coverages) if coverages else 0.0

    warnings: list[str] = []
    if used < 15:
        warnings.append("有效帧偏少，建议至少 15-30 张不同姿态的有效画面。")
    if detected and used / detected < 0.75:
        warnings.append("离群帧比例较高，请检查是否有模糊、反光或标定板裁切。")
    if rms > 0.8:
        warnings.append("RMS 重投影误差偏高，工业测量场景建议控制在 0.5 px 左右或更低。")
    if average_coverage < 0.12:
        warnings.append("标定板画面覆盖面积偏小，建议增加近距离拍摄样本。")
    if max_coverage < 0.25:
        warnings.append("缺少大幅覆盖画面的样本，边缘畸变参数可能不稳定。")
    if result.get("model") in {"pinhole_rational", "pinhole_thin_prism"} and used < 25:
        warnings.append("当前模型参数较多，建议提供 25 张以上高质量有效帧。")
    if result.get("model") == "fisheye" and average_coverage < 0.18:
        warnings.append("鱼眼镜头需要覆盖画面边缘，否则边缘校正质量会下降。")

    grade = "D"
    if rms <= 0.35 and used >= 30 and average_coverage >= 0.18:
        grade = "A"
    elif rms <= 0.55 and used >= 20 and average_coverage >= 0.14:
        grade = "B"
    elif rms <= 0.9 and used >= 10:
        grade = "C"

    return {
        "grade": grade,
        "warnings": warnings,
        "average_board_coverage": round(average_coverage, 6),
        "max_board_coverage": round(max_coverage, 6),
        "detected_frame_ratio": round(used / detected, 6) if detected else 0,
    }
