# 工业相机内参标定平台

一个可部署给团队使用的相机内参标定网站。前端使用 React + Vite，后端使用 FastAPI 编排 OpenCV，支持 Python 和 C++ 两种标定后端。

## 功能

- 支持视频上传、图片文件夹上传、视频均匀抽帧。
- 支持棋盘格、对称圆点阵、非对称圆点阵。
- 支持针孔径向 2/3 参数、针孔标准 5 参数、Rational 8 参数、Thin Prism 12 参数、Fisheye 4 参数。
- 输出 `result.json` 和 OpenCV YAML `camera.yml`。
- 返回 RMS、逐帧重投影误差、有效帧、离群帧、覆盖率、质量等级和质量提示。
- 兼容参考页的 `/api/calibrate` + `/api/jobs/{job_id}` 异步任务模式。

## 快速启动

### Docker 部署

```bash
docker compose up --build -d
```

访问：

```text
http://localhost:8000
```

### 本地开发

后端：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

访问：

```text
http://localhost:5173
```

### 构建 C++ 后端

```bash
sudo apt-get install -y cmake build-essential libopencv-dev pkg-config
cmake -S backend/cpp -B backend/cpp/build
cmake --build backend/cpp/build -j
```

如果二进制不在默认位置：

```bash
export CALIBRATION_CPP_BINARY=/absolute/path/to/calibration_cpp
```

## 文档

- [部署说明](docs/DEPLOYMENT.md)
- [使用手册](docs/USER_GUIDE.md)
- [标定前置知识与模型选择](docs/CALIBRATION_KNOWLEDGE.md)
- [API 说明](docs/API.md)
- [后端实现说明](docs/BACKENDS.md)

## OpenCV 官方参考

实现参考了 OpenCV 官方示例中的流程和接口用法：

- Python 示例：<https://github.com/opencv/opencv/blob/4.x/samples/python/calibrate.py>
- C++ 示例：<https://github.com/opencv/opencv/blob/4.x/samples/cpp/calibration.cpp>
- OpenCV calib3d 模块：<https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html>
