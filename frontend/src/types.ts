export type BackendId = "python" | "cpp";

export interface CapabilityOption {
  id: string;
  label: string;
  available?: boolean;
}

export interface ModelDefinition {
  label: string;
  family: string;
  distortion_names: string[];
  active_names: string[];
  description: string;
}

export interface Capabilities {
  backends: CapabilityOption[];
  models: Record<string, ModelDefinition>;
  targets: Record<string, { label: string; description: string }>;
  defaults: CalibrationFormState;
}

export interface CalibrationFormState {
  backend: string;
  model: string;
  target_type: string;
  board_cols: number;
  board_rows: number;
  square_size: number;
  max_frames: number;
  min_frames: number;
  outlier_percentile: number;
}

export interface JobState {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  percent: number;
  message: string;
  sampled?: number;
  total?: number;
  detected?: number;
  error?: string;
  result?: CalibrationResult;
}

export interface CalibrationResult {
  backend: string;
  model: string;
  model_label: string;
  target_type: string;
  board: {
    cols: number;
    rows: number;
    square_size: number;
  };
  image_size: {
    width: number;
    height: number;
  };
  opencv_version: string;
  rms_reprojection_error: number;
  camera_matrix: number[][];
  distortion_coefficients: number[];
  distortion_coefficient_names: string[];
  intrinsic_parameters: Record<string, number>;
  frames: {
    input: number;
    detected: number;
    used: number;
    rejected: number;
    rejected_indices: number[];
    per_view_reprojection_error: number[];
    used_views: Array<{
      index: number;
      source: string;
      coverage: number;
      spread_x: number;
      spread_y: number;
      reprojection_error: number;
      preview?: string | null;
    }>;
  };
  quality: {
    grade: string;
    warnings: string[];
    average_board_coverage: number;
    max_board_coverage: number;
    detected_frame_ratio: number;
  };
  artifacts: {
    result_json: string;
    opencv_yaml: string;
  };
}
