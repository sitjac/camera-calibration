import type { Capabilities, CalibrationFormState, JobState } from "./types";

const apiBaseUrl = normalizeApiBaseUrl(import.meta.env.VITE_API_BASE_URL);

const supportedImageExtensions = new Set([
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
]);

export async function fetchCapabilities(): Promise<Capabilities> {
  const response = await fetch(apiUrl("/api/capabilities"));
  if (!response.ok) {
    throw new Error("无法读取后端能力。");
  }
  return response.json();
}

export async function submitCalibration(
  form: CalibrationFormState,
  videos: File[],
  images: File[],
): Promise<{ job_id: string; status_url: string }> {
  const formData = new FormData();
  Object.entries(form).forEach(([key, value]) => formData.append(key, String(value)));
  formData.append("pattern", form.target_type);
  videos.forEach((file) => formData.append("video", file, file.name));
  images.filter(isSupportedImageFile).forEach((file) => {
    const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
    formData.append("images", file, relativePath);
  });

  const response = await fetch(apiUrl("/api/calibrate"), { method: "POST", body: formData });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || "任务创建失败。");
  }
  return payload;
}

export async function fetchJob(jobId: string): Promise<JobState> {
  const response = await fetch(apiUrl(`/api/jobs/${jobId}`));
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || "任务状态读取失败。");
  }
  return payload;
}

export function isSupportedImageFile(file: File): boolean {
  return supportedImageExtensions.has(fileExtension(file.name)) && file.size > 0;
}

export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${apiBaseUrl}${normalizedPath}`;
}

export function fileExtension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot >= 0 ? name.slice(dot).toLowerCase() : "";
}

function normalizeApiBaseUrl(value: string | undefined): string {
  return (value || "").trim().replace(/\/+$/, "");
}
