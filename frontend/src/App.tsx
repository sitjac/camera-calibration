import {
  AlertTriangle,
  BadgeCheck,
  Camera,
  CheckCircle2,
  Cpu,
  Download,
  FileArchive,
  FileJson,
  FolderOpen,
  Gauge,
  Image as ImageIcon,
  Play,
  Settings2,
  TerminalSquare,
  UploadCloud,
} from "lucide-react";
import type { ChangeEvent, FormEvent, InputHTMLAttributes, ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";
import { apiUrl, fetchCapabilities, fetchJob, isSupportedImageFile, submitCalibration } from "./api";
import type { CalibrationFormState, CalibrationResult, Capabilities, JobState } from "./types";

const fallbackCapabilities: Capabilities = {
  backends: [
    { id: "python", label: "Python OpenCV", available: true },
    { id: "cpp", label: "C++ OpenCV", available: false },
  ],
  models: {
    pinhole_radial2: {
      label: "针孔径向 K1-K2",
      family: "pinhole",
      distortion_names: ["k1", "k2", "p1", "p2", "k3"],
      active_names: ["k1", "k2"],
      description: "固定切向畸变和 k3。",
    },
    pinhole_standard: {
      label: "针孔标准 5 参数",
      family: "pinhole",
      distortion_names: ["k1", "k2", "p1", "p2", "k3"],
      active_names: ["k1", "k2", "p1", "p2", "k3"],
      description: "OpenCV 常用 5 参数模型。",
    },
    fisheye: {
      label: "Fisheye K1-K4",
      family: "fisheye",
      distortion_names: ["k1", "k2", "k3", "k4"],
      active_names: ["k1", "k2", "k3", "k4"],
      description: "OpenCV fisheye 模型。",
    },
  },
  targets: {
    chessboard: { label: "棋盘格", description: "内部交点。" },
    circles_grid: { label: "对称圆点阵", description: "圆点中心。" },
    asymmetric_circles_grid: { label: "非对称圆点阵", description: "圆点中心。" },
  },
  defaults: {
    backend: "python",
    model: "pinhole_standard",
    target_type: "chessboard",
    board_cols: 11,
    board_rows: 8,
    square_size: 1,
    max_frames: 80,
    min_frames: 12,
    outlier_percentile: 90,
  },
};

const directoryAttributes = {
  webkitdirectory: "",
  directory: "",
} as InputHTMLAttributes<HTMLInputElement> & { webkitdirectory: string; directory: string };
const calibrationTargetUrl = `${import.meta.env.BASE_URL}calibration-target.svg`;

export default function App() {
  const [capabilities, setCapabilities] = useState<Capabilities>(fallbackCapabilities);
  const [form, setForm] = useState<CalibrationFormState>(fallbackCapabilities.defaults);
  const [videos, setVideos] = useState<File[]>([]);
  const [rawImages, setRawImages] = useState<File[]>([]);
  const [job, setJob] = useState<JobState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const images = useMemo(() => rawImages.filter(isSupportedImageFile), [rawImages]);
  const selectedSize = useMemo(
    () => [...videos, ...images].reduce((sum, file) => sum + file.size, 0),
    [videos, images],
  );

  useEffect(() => {
    fetchCapabilities()
      .then((payload) => {
        setCapabilities(payload);
        setForm(payload.defaults);
      })
      .catch(() => setCapabilities(fallbackCapabilities));
  }, []);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") {
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const nextJob = await fetchJob(job.job_id);
        setJob(nextJob);
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : "任务状态读取失败。");
      }
    }, 700);
    return () => window.clearTimeout(timer);
  }, [job]);

  function updateField(name: keyof CalibrationFormState, value: string) {
    const numericFields = new Set(["board_cols", "board_rows", "square_size", "max_frames", "min_frames", "outlier_percentile"]);
    setForm((current) => ({
      ...current,
      [name]: numericFields.has(name) ? Number(value) : value,
    }));
  }

  function onVideoChange(event: ChangeEvent<HTMLInputElement>) {
    setVideos(Array.from(event.target.files || []));
  }

  function onImageChange(event: ChangeEvent<HTMLInputElement>) {
    setRawImages(Array.from(event.target.files || []));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setJob(null);
    if (!videos.length && !images.length) {
      setError("请上传视频，或选择包含标定图片的文件夹。");
      return;
    }
    setBusy(true);
    try {
      const created = await submitCalibration(form, videos, images);
      setJob({
        job_id: created.job_id,
        status: "queued",
        stage: "queued",
        percent: 0,
        message: "任务已创建",
      });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "任务创建失败。");
    } finally {
      setBusy(false);
    }
  }

  const model = capabilities.models[form.model];
  const result = job?.result;

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark"><Camera size={20} /></span>
          <div>
            <strong>工业相机内参标定平台</strong>
            <span>OpenCV calibration workbench</span>
          </div>
        </div>
        <div className="topbar-status">
          <span><BadgeCheck size={16} /> Python</span>
          <span className={capabilities.backends.find((item) => item.id === "cpp")?.available ? "" : "muted"}>
            <TerminalSquare size={16} /> C++
          </span>
        </div>
      </header>

      <section className="workspace">
        <form className="control-panel" onSubmit={onSubmit}>
          <div className="panel-title">
            <div>
              <span>输入与参数</span>
              <h1>相机内参标定</h1>
            </div>
            <button className="icon-button" title="开始标定" disabled={busy || job?.status === "running" || job?.status === "queued"}>
              <Play size={18} />
            </button>
          </div>

          <label className="dropzone">
            <input type="file" accept="video/*" multiple onChange={onVideoChange} />
            <UploadCloud size={28} />
            <strong>{videos.length ? `${videos.length} 个视频` : "选择视频"}</strong>
            <span>{videos.slice(0, 2).map((file) => file.name).join("、") || "MP4、MOV、AVI、MKV"}</span>
          </label>

          <label className="dropzone secondary">
            <input type="file" multiple onChange={onImageChange} {...directoryAttributes} />
            <FolderOpen size={28} />
            <strong>{images.length ? `${images.length} 张图片` : "选择图片文件夹"}</strong>
            <span>{rawImages.length - images.length > 0 ? `已忽略 ${rawImages.length - images.length} 个非图片文件` : "JPG、PNG、BMP、TIFF、WEBP"}</span>
          </label>

          <div className="file-strip">
            <FileArchive size={16} />
            <span>{formatBytes(selectedSize)}</span>
            <span>{videos.length + images.length} 个输入文件</span>
          </div>

          <div className="field-grid">
            <label>
              <span><Cpu size={14} /> 后端</span>
              <select value={form.backend} onChange={(event) => updateField("backend", event.target.value)}>
                {capabilities.backends.map((backend) => (
                  <option key={backend.id} value={backend.id} disabled={backend.available === false}>
                    {backend.label}{backend.available === false ? "（未构建）" : ""}
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span><Settings2 size={14} /> 模型</span>
              <select value={form.model} onChange={(event) => updateField("model", event.target.value)}>
                {Object.entries(capabilities.models).map(([id, item]) => (
                  <option key={id} value={id}>{item.label}</option>
                ))}
              </select>
            </label>

            <label>
              <span>标定板</span>
              <select value={form.target_type} onChange={(event) => updateField("target_type", event.target.value)}>
                {Object.entries(capabilities.targets).map(([id, item]) => (
                  <option key={id} value={id}>{item.label}</option>
                ))}
              </select>
            </label>

            <label>
              <span>格子间距</span>
              <input type="number" min="0.0001" step="0.0001" value={form.square_size} onChange={(event) => updateField("square_size", event.target.value)} />
            </label>

            <label>
              <span>内角点列数</span>
              <input type="number" min="3" value={form.board_cols} onChange={(event) => updateField("board_cols", event.target.value)} />
            </label>

            <label>
              <span>内角点行数</span>
              <input type="number" min="3" value={form.board_rows} onChange={(event) => updateField("board_rows", event.target.value)} />
            </label>

            <label>
              <span>最大抽帧</span>
              <input type="number" min="10" max="500" value={form.max_frames} onChange={(event) => updateField("max_frames", event.target.value)} />
            </label>

            <label>
              <span>最少有效帧</span>
              <input type="number" min="6" max="200" value={form.min_frames} onChange={(event) => updateField("min_frames", event.target.value)} />
            </label>
          </div>

          <label className="slider-field">
            <span>离群分位数 <strong>{form.outlier_percentile}%</strong></span>
            <input type="range" min="70" max="98" value={form.outlier_percentile} onChange={(event) => updateField("outlier_percentile", event.target.value)} />
          </label>

          <button className="primary-action" disabled={busy || job?.status === "running" || job?.status === "queued"}>
            <Play size={18} />
            <span>{busy ? "正在上传" : "开始标定"}</span>
          </button>
        </form>

        <section className="main-panel">
          <div className="summary-band">
            <div>
              <span>模型</span>
              <strong>{model?.label || form.model}</strong>
            </div>
            <div>
              <span>OpenCV 参数</span>
              <strong>{model?.active_names.join(", ") || "-"}</strong>
            </div>
            <img src={calibrationTargetUrl} alt="" />
          </div>

          {error && (
            <div className="notice error">
              <AlertTriangle size={18} />
              <span>{error}</span>
            </div>
          )}

          {job ? <Progress job={job} /> : <EmptyState />}
          {result ? <ResultView result={result} jobId={job.job_id} /> : null}
        </section>
      </section>
    </main>
  );
}

function EmptyState() {
  return (
    <div className="empty-state">
      <ImageIcon size={32} />
      <strong>等待输入</strong>
      <span>上传样本后开始检测角点、估计内参、计算质量指标。</span>
    </div>
  );
}

function Progress({ job }: { job: JobState }) {
  const percent = Math.max(0, Math.min(100, Number(job.percent || 0)));
  const isFailed = job.status === "failed";
  return (
    <section className={`progress-panel ${isFailed ? "failed" : ""}`}>
      <div className="progress-head">
        <div>
          <span>{stageName(job.stage)}</span>
          <strong>{job.message || "处理中"}</strong>
        </div>
        <b>{percent}%</b>
      </div>
      <div className="progress-track"><div style={{ width: `${percent}%` }} /></div>
      <div className="progress-meta">
        <span>状态 {statusName(job.status)}</span>
        {typeof job.total === "number" ? <span>样本 {job.sampled || 0}/{job.total}</span> : null}
        {typeof job.detected === "number" ? <span>检测 {job.detected}</span> : null}
      </div>
    </section>
  );
}

function ResultView({ result, jobId }: { result: CalibrationResult; jobId: string }) {
  const previewItems = result.frames.used_views.filter((view) => view.preview).slice(0, 6);
  return (
    <section className="result-panel">
      <div className="result-head">
        <div>
          <span>结果</span>
          <h2>质量等级 {result.quality.grade}</h2>
        </div>
        <div className="download-actions">
          <a title="下载 JSON" href={apiUrl(`/api/jobs/${jobId}/artifacts/result.json`)}><FileJson size={16} /> JSON</a>
          <a title="下载 OpenCV YAML" href={apiUrl(`/api/jobs/${jobId}/artifacts/camera.yml`)}><Download size={16} /> YAML</a>
        </div>
      </div>

      <div className="metric-grid">
        <Metric icon={<Gauge size={18} />} label="RMS" value={formatNumber(result.rms_reprojection_error)} />
        <Metric icon={<CheckCircle2 size={18} />} label="有效帧" value={String(result.frames.used)} />
        <Metric icon={<ImageIcon size={18} />} label="检测帧" value={String(result.frames.detected)} />
        <Metric icon={<Camera size={18} />} label="分辨率" value={`${result.image_size.width}x${result.image_size.height}`} />
      </div>

      {result.quality.warnings.length ? (
        <div className="warning-list">
          {result.quality.warnings.map((warning) => (
            <div key={warning}><AlertTriangle size={16} /> <span>{warning}</span></div>
          ))}
        </div>
      ) : (
        <div className="notice ok"><CheckCircle2 size={18} /><span>未发现明显质量风险。</span></div>
      )}

      <div className="matrix-grid">
        <div>
          <h3>相机矩阵</h3>
          <pre>{JSON.stringify(roundNested(result.camera_matrix), null, 2)}</pre>
        </div>
        <div>
          <h3>畸变参数</h3>
          <pre>{JSON.stringify(namedDistortion(result), null, 2)}</pre>
        </div>
      </div>

      {previewItems.length ? (
        <div className="preview-grid">
          {previewItems.map((view) => (
            <img key={`${view.index}-${view.preview}`} src={apiUrl(`/api/jobs/${jobId}/${view.preview}`)} alt="" />
          ))}
        </div>
      ) : null}
    </section>
  );
}

function Metric({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <div className="metric">
      {icon}
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function namedDistortion(result: CalibrationResult) {
  return Object.fromEntries(
    result.distortion_coefficient_names.map((name, index) => [name, roundNumber(result.distortion_coefficients[index])]),
  );
}

function roundNested(matrix: number[][]) {
  return matrix.map((row) => row.map(roundNumber));
}

function roundNumber(value: number) {
  return Number(Number(value || 0).toFixed(8));
}

function formatNumber(value: number) {
  return Number(value || 0).toFixed(4);
}

function formatBytes(bytes: number) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

function statusName(status: string) {
  const names: Record<string, string> = {
    queued: "排队",
    running: "运行中",
    completed: "完成",
    failed: "失败",
  };
  return names[status] || status;
}

function stageName(stage: string) {
  const names: Record<string, string> = {
    queued: "等待",
    start: "启动",
    inspect: "整理输入",
    sample: "抽帧",
    detect: "角点检测",
    initial_calibration: "初次标定",
    refine: "离群处理",
    quality: "质量报告",
    done: "完成",
    failed: "失败",
    cpp: "C++ 标定",
  };
  return names[stage] || "处理";
}
