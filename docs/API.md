# API 说明

## `GET /api/health`

返回后端可用性。

```json
{
  "status": "ok",
  "python_backend": true,
  "cpp_backend": true,
  "cpp_binary": ".../calibration_cpp"
}
```

## `GET /api/capabilities`

返回可选后端、模型、标定板类型和默认参数。前端启动时会读取此接口。

## `POST /api/calibrate`

`multipart/form-data`。

| 字段 | 类型 | 默认值 |
| --- | --- | --- |
| `backend` | string | `python` |
| `model` | string | `pinhole_standard` |
| `target_type` | string | `chessboard` |
| `board_cols` | int | `11` |
| `board_rows` | int | `8` |
| `square_size` | float | `1.0` |
| `max_frames` | int | `80` |
| `min_frames` | int | `12` |
| `outlier_percentile` | float | `90` |
| `video` | file[] | 可选 |
| `images` | file[] | 可选 |

兼容字段：`pattern` 等价于 `target_type`。

兼容模型别名：`pinhole_2 -> pinhole_radial2`，`pinhole_3 -> pinhole_radial3`，`pinhole_5 -> pinhole_standard`。

返回：

```json
{
  "job_id": "3f7d7a9f2b11",
  "status_url": "/api/jobs/3f7d7a9f2b11"
}
```

## `GET /api/jobs/{job_id}`

返回任务状态。完成后包含 `result`。

```json
{
  "job_id": "3f7d7a9f2b11",
  "status": "completed",
  "stage": "done",
  "percent": 100,
  "message": "标定完成",
  "result": {
    "camera_matrix": [[1200.0, 0.0, 960.0], [0.0, 1198.0, 540.0], [0.0, 0.0, 1.0]],
    "distortion_coefficients": [-0.1, 0.03, 0.0, 0.0, -0.01],
    "rms_reprojection_error": 0.32
  }
}
```

## `GET /api/jobs/{job_id}/artifacts/result.json`

下载完整 JSON 结果。

## `GET /api/jobs/{job_id}/artifacts/camera.yml`

下载 OpenCV YAML。

## `GET /api/jobs/{job_id}/previews/{preview_name}`

读取角点检测预览图。
