# 后端实现说明

## 总体结构

```text
backend/app/main.py                 FastAPI 路由和任务编排
backend/app/services/frame_io.py     上传图片整理和视频抽帧
backend/app/services/python_backend.py Python OpenCV 标定
backend/app/services/cpp_backend.py  C++ CLI 包装器
backend/cpp/calibrator.cpp           C++ OpenCV 标定程序
```

FastAPI 负责上传、抽帧、任务状态、产物下载和质量报告。具体标定由后端实现完成。

## Python 后端

Python 后端使用 `opencv-contrib-python-headless`，核心步骤：

1. `cv.findChessboardCornersSB` 或 `cv.findChessboardCorners` 检测棋盘格。
2. `cv.cornerSubPix` 做亚像素优化。
3. 按模型选择 `calibrateCamera` 或 `fisheye.calibrate`。
4. 用 `projectPoints` 或 `fisheye.projectPoints` 计算逐帧重投影误差。
5. 剔除高误差帧后重标定。

## C++ 后端

C++ 后端是独立 CLI：

```bash
backend/cpp/build/calibration_cpp \
  --image-list /tmp/images.txt \
  --output /tmp/result.json \
  --model pinhole_standard \
  --target chessboard \
  --board-cols 11 \
  --board-rows 8 \
  --square-size 1 \
  --min-frames 12 \
  --outlier-percentile 90
```

FastAPI 通过 `CALIBRATION_CPP_BINARY` 定位该程序。C++ 输出结构与 Python 后端一致，方便前端和下游系统消费。

## 支持模型

| ID | OpenCV 调用 | 说明 |
| --- | --- | --- |
| `pinhole_radial2` | `calibrateCamera` | 固定切向畸变和 `k3-k6` |
| `pinhole_radial3` | `calibrateCamera` | 固定切向畸变和 `k4-k6` |
| `pinhole_standard` | `calibrateCamera` | 标准 5 参数 |
| `pinhole_rational` | `calibrateCamera + CALIB_RATIONAL_MODEL` | 8 参数 |
| `pinhole_thin_prism` | `calibrateCamera + CALIB_THIN_PRISM_MODEL` | 12 参数 |
| `fisheye` | `fisheye.calibrate` | 鱼眼 4 参数 |

## 官方参考

本项目没有复制 OpenCV 官方示例，而是参考其公开流程和接口：

- Python camera calibration sample: <https://github.com/opencv/opencv/blob/4.x/samples/python/calibrate.py>
- C++ camera calibration sample: <https://github.com/opencv/opencv/blob/4.x/samples/cpp/calibration.cpp>
- OpenCV calib3d documentation: <https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html>

## 扩展建议

- 增加 ChArUco 标定板，需要启用 `cv.aruco.CharucoDetector` 并记录 ArUco 字典。
- 增加相机序列号、镜头型号和工位信息，可以在 `/api/calibrate` 增加表单字段。
- 多实例部署应将任务队列放到 Celery/RQ，并把任务状态放到 Redis 或数据库。
