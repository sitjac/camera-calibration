from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


BackendName = Literal["python", "cpp"]
CalibrationModel = Literal[
    "pinhole_radial2",
    "pinhole_radial3",
    "pinhole_standard",
    "pinhole_rational",
    "pinhole_thin_prism",
    "fisheye",
]
TargetType = Literal["chessboard", "circles_grid", "asymmetric_circles_grid"]


@dataclass(frozen=True)
class CalibrationConfig:
    backend: str
    model: str
    target_type: str
    board_cols: int
    board_rows: int
    square_size: float
    max_frames: int
    min_frames: int
    outlier_percentile: float

    def validate(self) -> None:
        if self.backend not in {"python", "cpp"}:
            raise ValueError("后端必须是 python 或 cpp。")
        if self.model not in MODEL_DEFINITIONS:
            raise ValueError(f"不支持的标定模型：{self.model}")
        if self.target_type not in TARGET_DEFINITIONS:
            raise ValueError(f"不支持的标定板类型：{self.target_type}")
        if self.board_cols < 3 or self.board_rows < 3:
            raise ValueError("内角点列数和行数都必须大于等于 3。")
        if self.square_size <= 0:
            raise ValueError("格子间距必须大于 0。")
        if self.max_frames < 10:
            raise ValueError("最大抽帧数不能小于 10。")
        if self.min_frames < 6:
            raise ValueError("最少有效帧不能小于 6。")
        if not 50 <= self.outlier_percentile <= 99:
            raise ValueError("离群阈值分位数必须在 50 到 99 之间。")


MODEL_DEFINITIONS: dict[str, dict[str, object]] = {
    "pinhole_radial2": {
        "label": "针孔径向 K1-K2",
        "family": "pinhole",
        "distortion_names": ["k1", "k2", "p1", "p2", "k3"],
        "active_names": ["k1", "k2"],
        "description": "固定切向畸变和 k3-k6，适合低畸变工业镜头或样本数量较少的场景。",
    },
    "pinhole_radial3": {
        "label": "针孔径向 K1-K3",
        "family": "pinhole",
        "distortion_names": ["k1", "k2", "p1", "p2", "k3"],
        "active_names": ["k1", "k2", "k3"],
        "description": "固定切向畸变，估计 k1、k2、k3，适合有轻中度径向畸变的镜头。",
    },
    "pinhole_standard": {
        "label": "针孔标准 5 参数",
        "family": "pinhole",
        "distortion_names": ["k1", "k2", "p1", "p2", "k3"],
        "active_names": ["k1", "k2", "p1", "p2", "k3"],
        "description": "OpenCV 常用 5 参数模型，包含径向和切向畸变。",
    },
    "pinhole_rational": {
        "label": "针孔 Rational 8 参数",
        "family": "pinhole",
        "distortion_names": ["k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6"],
        "active_names": ["k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6"],
        "description": "启用 CALIB_RATIONAL_MODEL，适合广角但非鱼眼的镜头。",
    },
    "pinhole_thin_prism": {
        "label": "针孔薄棱镜 12 参数",
        "family": "pinhole",
        "distortion_names": [
            "k1",
            "k2",
            "p1",
            "p2",
            "k3",
            "k4",
            "k5",
            "k6",
            "s1",
            "s2",
            "s3",
            "s4",
        ],
        "active_names": [
            "k1",
            "k2",
            "p1",
            "p2",
            "k3",
            "k4",
            "k5",
            "k6",
            "s1",
            "s2",
            "s3",
            "s4",
        ],
        "description": "启用 rational 和 thin-prism 项，适合高精度镜头建模，要求样本质量更高。",
    },
    "fisheye": {
        "label": "Fisheye K1-K4",
        "family": "fisheye",
        "distortion_names": ["k1", "k2", "k3", "k4"],
        "active_names": ["k1", "k2", "k3", "k4"],
        "description": "OpenCV fisheye 模型，适合视场角很大的鱼眼镜头。",
    },
}


MODEL_ALIASES = {
    "pinhole_2": "pinhole_radial2",
    "pinhole_3": "pinhole_radial3",
    "pinhole_5": "pinhole_standard",
}


TARGET_ALIASES = {
    "chessboard": "chessboard",
    "circles": "circles_grid",
    "acircles": "asymmetric_circles_grid",
}


def normalize_model(model: str) -> str:
    return MODEL_ALIASES.get(model, model)


def normalize_target(target_type: str) -> str:
    return TARGET_ALIASES.get(target_type, target_type)


TARGET_DEFINITIONS: dict[str, dict[str, str]] = {
    "chessboard": {
        "label": "棋盘格",
        "description": "输入列数/行数为内部交点数量。",
    },
    "circles_grid": {
        "label": "对称圆点阵",
        "description": "输入列数/行数为圆点中心数量。",
    },
    "asymmetric_circles_grid": {
        "label": "非对称圆点阵",
        "description": "输入列数/行数为圆点中心数量。",
    },
}


SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".dib",
    ".tif",
    ".tiff",
    ".webp",
    ".pbm",
    ".pgm",
    ".ppm",
    ".pxm",
    ".pnm",
}


SUPPORTED_VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".m4v",
    ".webm",
    ".mpg",
    ".mpeg",
}
