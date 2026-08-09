# 部署说明

## 推荐部署方式

生产环境推荐使用 Docker Compose。镜像会完成三件事：

1. 构建 React 前端静态资源。
2. 安装 Python 后端依赖。
3. 编译 C++ OpenCV 标定程序。

```bash
docker compose up --build -d
docker compose logs -f camera-calibration
```

默认端口是 `8000`，任务文件保存在 Docker volume `calibration_jobs`。

## 本地开发部署

启动后端：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

启动前端：

```bash
cd frontend
npm install
npm run dev
```

Vite 会把 `/api` 代理到 `http://127.0.0.1:8000`。

## 单进程静态部署

先构建前端：

```bash
cd frontend
npm install
npm run build
cd ..
```

再让 FastAPI 托管静态资源：

```bash
export CALIBRATION_FRONTEND_DIR=$PWD/frontend/dist
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

## GitHub Pages 静态前端部署

GitHub Pages 只能托管静态文件，不能运行 FastAPI、OpenCV 或 C++ 标定程序。因此 Pages 部署只适合发布前端页面，后端仍然需要用 Docker、云服务器、Render/Fly.io 或公司内网服务单独部署成一个可访问的 HTTPS API。

本仓库已提供 `.github/workflows/deploy-pages.yml`。推送到 `main` 或 `master` 后，GitHub Actions 会构建 `frontend/dist` 并发布到 Pages。

### 后端准备

先把后端部署到一个公网或内网可访问地址，例如：

```text
https://calibration-api.example.com
```

确认浏览器能访问：

```bash
curl https://calibration-api.example.com/api/health
```

如果前端和后端不是同一个域名，后端需要允许 Pages 域名跨域访问。当前开发配置允许所有来源，生产环境建议把 `backend/app/main.py` 中的 CORS 来源收紧到：

```text
https://<USERNAME>.github.io
```

### GitHub 仓库设置

1. 进入仓库的 `Settings -> Pages`。
2. 在 `Build and deployment` 中把 `Source` 设为 `GitHub Actions`。
3. 进入 `Settings -> Secrets and variables -> Actions -> Variables`。
4. 添加变量：

| 变量 | 示例 | 说明 |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `https://calibration-api.example.com` | 前端请求的 FastAPI 后端地址，不包含末尾 `/api` |
| `VITE_BASE_PATH` | `/camera_calibration/` | 可选。项目页路径，默认由 workflow 使用仓库名生成 |

普通项目页的访问地址通常是：

```text
https://<USERNAME>.github.io/<REPO>/
```

这时 `VITE_BASE_PATH` 应为：

```text
/<REPO>/
```

如果使用自定义域名并部署到站点根路径，例如 `https://calibration.example.com/`，则把 `VITE_BASE_PATH` 设为：

```text
/
```

### 本地验证 Pages 构建

在推送前可以本地构建一次：

```bash
cd frontend
VITE_BASE_PATH=/camera_calibration/ \
VITE_API_BASE_URL=https://calibration-api.example.com \
npm run build
npm run preview
```

预览页面能打开只能说明静态资源路径正确；真实标定还依赖 `VITE_API_BASE_URL` 指向的后端可用、支持 HTTPS，并允许当前 Pages 域名跨域上传文件。

## C++ 后端依赖

Ubuntu/Debian：

```bash
sudo apt-get update
sudo apt-get install -y cmake build-essential libopencv-dev pkg-config
cmake -S backend/cpp -B backend/cpp/build
cmake --build backend/cpp/build -j
```

健康检查：

```bash
curl http://127.0.0.1:8000/api/health
```

返回中的 `cpp_backend: true` 表示 C++ 后端可用。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CALIBRATION_WORKDIR` | `./data/jobs` | 上传文件、抽帧、结果产物目录 |
| `CALIBRATION_FRONTEND_DIR` | `./frontend/dist` | 前端静态资源目录 |
| `CALIBRATION_CPP_BINARY` | `./backend/cpp/build/calibration_cpp` | C++ 标定程序路径 |
| `VITE_BASE_PATH` | `/` | 前端构建后的静态资源基础路径，GitHub Pages 项目页通常设为 `/<REPO>/` |
| `VITE_API_BASE_URL` | 空 | 前端构建时注入的后端 API 域名，留空表示同源请求 |

## Nginx 反向代理示例

```nginx
server {
    listen 80;
    server_name calibration.example.com;

    client_max_body_size 4g;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## 生产注意事项

- 单机内存任务状态适合小团队使用；多实例部署时需要把任务状态迁移到 Redis/PostgreSQL。
- 上传视频较大时，应设置反向代理的 `client_max_body_size` 和超时时间。
- 工业现场建议固定 OpenCV 版本，并记录到标定报告中。
- 标定结果需要和相机序列号、镜头型号、焦距档位、分辨率、温度条件一起归档。
