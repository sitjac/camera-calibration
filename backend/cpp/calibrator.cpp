#include <opencv2/calib3d.hpp>
#include <opencv2/core.hpp>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using std::string;
using std::vector;

struct Args {
    string imageList;
    string output;
    string model = "pinhole_standard";
    string target = "chessboard";
    int boardCols = 11;
    int boardRows = 8;
    double squareSize = 1.0;
    int minFrames = 12;
    double outlierPercentile = 90.0;
};

struct Detection {
    string source;
    vector<cv::Point2f> imagePoints;
    vector<cv::Point3f> objectPoints;
    double coverage = 0.0;
    double spreadX = 0.0;
    double spreadY = 0.0;
};

struct CalibrationResult {
    double rms = 0.0;
    cv::Mat cameraMatrix;
    cv::Mat distortion;
    vector<double> perViewErrors;
    vector<int> indices;
    vector<string> flags;
};

static void require(bool condition, const string& message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

static Args parseArgs(int argc, char** argv) {
    Args args;
    for (int i = 1; i < argc; ++i) {
        string key = argv[i];
        auto next = [&]() -> string {
            require(i + 1 < argc, "Missing value for " + key);
            return argv[++i];
        };
        if (key == "--image-list") args.imageList = next();
        else if (key == "--output") args.output = next();
        else if (key == "--model") args.model = next();
        else if (key == "--target") args.target = next();
        else if (key == "--board-cols") args.boardCols = std::stoi(next());
        else if (key == "--board-rows") args.boardRows = std::stoi(next());
        else if (key == "--square-size") args.squareSize = std::stod(next());
        else if (key == "--min-frames") args.minFrames = std::stoi(next());
        else if (key == "--outlier-percentile") args.outlierPercentile = std::stod(next());
        else throw std::runtime_error("Unknown argument: " + key);
    }
    require(!args.imageList.empty(), "--image-list is required");
    require(!args.output.empty(), "--output is required");
    require(args.boardCols >= 3 && args.boardRows >= 3, "board size must be at least 3 x 3");
    require(args.squareSize > 0, "square size must be positive");
    require(args.minFrames >= 6, "min frames must be at least 6");
    return args;
}

static vector<string> readImageList(const string& path) {
    std::ifstream input(path);
    require(input.good(), "Cannot read image list: " + path);
    vector<string> paths;
    string line;
    while (std::getline(input, line)) {
        if (!line.empty()) {
            paths.push_back(line);
        }
    }
    return paths;
}

static vector<cv::Point3f> buildObjectPoints(const Args& args) {
    vector<cv::Point3f> points;
    points.reserve(static_cast<size_t>(args.boardCols * args.boardRows));
    for (int row = 0; row < args.boardRows; ++row) {
        for (int col = 0; col < args.boardCols; ++col) {
            if (args.target == "asymmetric_circles_grid") {
                points.emplace_back(static_cast<float>((2 * col + row % 2) * args.squareSize),
                                    static_cast<float>(row * args.squareSize), 0.0f);
            } else {
                points.emplace_back(static_cast<float>(col * args.squareSize),
                                    static_cast<float>(row * args.squareSize), 0.0f);
            }
        }
    }
    return points;
}

static void computeCoverage(const vector<cv::Point2f>& points, const cv::Size& imageSize,
                            double& coverage, double& spreadX, double& spreadY) {
    vector<cv::Point2f> hull;
    cv::convexHull(points, hull);
    coverage = cv::contourArea(hull) / std::max(1, imageSize.width * imageSize.height);
    auto minmaxX = std::minmax_element(points.begin(), points.end(), [](const auto& a, const auto& b) {
        return a.x < b.x;
    });
    auto minmaxY = std::minmax_element(points.begin(), points.end(), [](const auto& a, const auto& b) {
        return a.y < b.y;
    });
    spreadX = (minmaxX.second->x - minmaxX.first->x) / std::max(1, imageSize.width);
    spreadY = (minmaxY.second->y - minmaxY.first->y) / std::max(1, imageSize.height);
}

static bool detectTarget(const string& path, const Args& args, const vector<cv::Point3f>& objectTemplate,
                         Detection& detection, cv::Size& imageSize) {
    cv::Mat gray = cv::imread(path, cv::IMREAD_GRAYSCALE);
    if (gray.empty()) {
        return false;
    }
    if (imageSize.width == 0) {
        imageSize = gray.size();
    } else {
        require(imageSize == gray.size(), "Input image resolutions are inconsistent");
    }

    cv::Size patternSize(args.boardCols, args.boardRows);
    vector<cv::Point2f> corners;
    bool found = false;
    if (args.target == "chessboard") {
        int flags = cv::CALIB_CB_ADAPTIVE_THRESH | cv::CALIB_CB_NORMALIZE_IMAGE;
        found = cv::findChessboardCorners(gray, patternSize, corners, flags);
        if (found) {
            cv::cornerSubPix(
                gray, corners, cv::Size(11, 11), cv::Size(-1, -1),
                cv::TermCriteria(cv::TermCriteria::EPS + cv::TermCriteria::COUNT, 40, 0.001));
        }
    } else if (args.target == "circles_grid") {
        found = cv::findCirclesGrid(gray, patternSize, corners, cv::CALIB_CB_SYMMETRIC_GRID);
    } else if (args.target == "asymmetric_circles_grid") {
        found = cv::findCirclesGrid(gray, patternSize, corners, cv::CALIB_CB_ASYMMETRIC_GRID);
    } else {
        throw std::runtime_error("Unsupported target type: " + args.target);
    }
    if (!found) {
        return false;
    }
    detection.source = path;
    detection.imagePoints = corners;
    detection.objectPoints = objectTemplate;
    computeCoverage(corners, imageSize, detection.coverage, detection.spreadX, detection.spreadY);
    return true;
}

static int pinholeFlags(const string& model, vector<string>& names) {
    const int fixHigh = cv::CALIB_FIX_K4 | cv::CALIB_FIX_K5 | cv::CALIB_FIX_K6;
    if (model == "pinhole_radial2") {
        names = {"CALIB_ZERO_TANGENT_DIST", "CALIB_FIX_K3", "CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"};
        return cv::CALIB_ZERO_TANGENT_DIST | cv::CALIB_FIX_K3 | fixHigh;
    }
    if (model == "pinhole_radial3") {
        names = {"CALIB_ZERO_TANGENT_DIST", "CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"};
        return cv::CALIB_ZERO_TANGENT_DIST | fixHigh;
    }
    if (model == "pinhole_standard") {
        names = {"CALIB_FIX_K4", "CALIB_FIX_K5", "CALIB_FIX_K6"};
        return fixHigh;
    }
    if (model == "pinhole_rational") {
        names = {"CALIB_RATIONAL_MODEL"};
        return cv::CALIB_RATIONAL_MODEL;
    }
    if (model == "pinhole_thin_prism") {
        names = {"CALIB_RATIONAL_MODEL", "CALIB_THIN_PRISM_MODEL"};
        return cv::CALIB_RATIONAL_MODEL | cv::CALIB_THIN_PRISM_MODEL;
    }
    throw std::runtime_error("Unsupported pinhole model: " + model);
}

static vector<double> computePinholeErrors(const vector<vector<cv::Point3f>>& objectPoints,
                                           const vector<vector<cv::Point2f>>& imagePoints,
                                           const vector<cv::Mat>& rvecs, const vector<cv::Mat>& tvecs,
                                           const cv::Mat& cameraMatrix, const cv::Mat& distortion) {
    vector<double> errors;
    for (size_t i = 0; i < objectPoints.size(); ++i) {
        vector<cv::Point2f> projected;
        cv::projectPoints(objectPoints[i], rvecs[i], tvecs[i], cameraMatrix, distortion, projected);
        double err = cv::norm(imagePoints[i], projected, cv::NORM_L2);
        errors.push_back(err / std::sqrt(static_cast<double>(projected.size())));
    }
    return errors;
}

static vector<double> computeFisheyeErrors(const vector<vector<cv::Point3f>>& objectPoints,
                                           const vector<vector<cv::Point2f>>& imagePoints,
                                           const vector<cv::Mat>& rvecs, const vector<cv::Mat>& tvecs,
                                           const cv::Mat& cameraMatrix, const cv::Mat& distortion) {
    vector<double> errors;
    for (size_t i = 0; i < objectPoints.size(); ++i) {
        vector<cv::Point2f> projected;
        cv::fisheye::projectPoints(objectPoints[i], projected, rvecs[i], tvecs[i], cameraMatrix, distortion);
        double err = cv::norm(imagePoints[i], projected, cv::NORM_L2);
        errors.push_back(err / std::sqrt(static_cast<double>(projected.size())));
    }
    return errors;
}

static CalibrationResult runCalibration(const vector<Detection>& detections, const Args& args,
                                        const vector<int>& indices, const cv::Size& imageSize) {
    vector<vector<cv::Point3f>> objectPoints;
    vector<vector<cv::Point2f>> imagePoints;
    for (int index : indices) {
        objectPoints.push_back(detections.at(static_cast<size_t>(index)).objectPoints);
        imagePoints.push_back(detections.at(static_cast<size_t>(index)).imagePoints);
    }

    CalibrationResult result;
    result.indices = indices;
    if (args.model == "fisheye") {
        result.cameraMatrix = cv::Mat::eye(3, 3, CV_64F);
        result.distortion = cv::Mat::zeros(4, 1, CV_64F);
        vector<cv::Mat> rvecs, tvecs;
        int flags = cv::fisheye::CALIB_RECOMPUTE_EXTRINSIC | cv::fisheye::CALIB_FIX_SKEW;
        result.rms = cv::fisheye::calibrate(
            objectPoints, imagePoints, imageSize, result.cameraMatrix, result.distortion, rvecs, tvecs, flags,
            cv::TermCriteria(cv::TermCriteria::EPS + cv::TermCriteria::COUNT, 120, 1e-7));
        result.perViewErrors = computeFisheyeErrors(objectPoints, imagePoints, rvecs, tvecs, result.cameraMatrix, result.distortion);
        result.flags = {"fisheye.CALIB_RECOMPUTE_EXTRINSIC", "fisheye.CALIB_FIX_SKEW"};
    } else {
        vector<cv::Mat> rvecs, tvecs;
        int flags = pinholeFlags(args.model, result.flags);
        result.rms = cv::calibrateCamera(
            objectPoints, imagePoints, imageSize, result.cameraMatrix, result.distortion, rvecs, tvecs, flags,
            cv::TermCriteria(cv::TermCriteria::EPS + cv::TermCriteria::COUNT, 100, 1e-7));
        result.perViewErrors = computePinholeErrors(objectPoints, imagePoints, rvecs, tvecs, result.cameraMatrix, result.distortion);
    }
    return result;
}

static double percentile(vector<double> values, double percent) {
    if (values.empty()) {
        return 0.0;
    }
    std::sort(values.begin(), values.end());
    double position = (percent / 100.0) * (values.size() - 1);
    size_t low = static_cast<size_t>(std::floor(position));
    size_t high = static_cast<size_t>(std::ceil(position));
    if (low == high) {
        return values[low];
    }
    return values[low] + (values[high] - values[low]) * (position - low);
}

static vector<int> selectInliers(const vector<double>& errors, int minFrames, double outlierPercentile) {
    if (static_cast<int>(errors.size()) <= minFrames + 2) {
        vector<int> all(errors.size());
        std::iota(all.begin(), all.end(), 0);
        return all;
    }
    vector<double> sorted = errors;
    std::sort(sorted.begin(), sorted.end());
    double med = sorted[sorted.size() / 2];
    double threshold = std::max(percentile(errors, outlierPercentile), med * 2.5);
    vector<int> keep;
    for (size_t i = 0; i < errors.size(); ++i) {
        if (errors[i] <= threshold) {
            keep.push_back(static_cast<int>(i));
        }
    }
    if (static_cast<int>(keep.size()) < minFrames) {
        keep.resize(errors.size());
        std::iota(keep.begin(), keep.end(), 0);
    }
    return keep;
}

static vector<string> distortionNames(const string& model) {
    if (model == "fisheye") return {"k1", "k2", "k3", "k4"};
    if (model == "pinhole_rational") return {"k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6"};
    if (model == "pinhole_thin_prism") return {"k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6", "s1", "s2", "s3", "s4"};
    return {"k1", "k2", "p1", "p2", "k3"};
}

static vector<double> flattenDistortion(const cv::Mat& distortion, size_t expected) {
    vector<double> values;
    cv::Mat flat = distortion.reshape(1, 1);
    for (int i = 0; i < flat.cols; ++i) {
        values.push_back(flat.at<double>(0, i));
    }
    while (values.size() < expected) {
        values.push_back(0.0);
    }
    if (values.size() > expected) {
        values.resize(expected);
    }
    return values;
}

static string jsonString(const string& value) {
    std::ostringstream out;
    out << '"';
    for (char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c == '\n') out << "\\n";
        else out << c;
    }
    out << '"';
    return out.str();
}

template <typename T>
static void writeNumberArray(std::ostream& out, const vector<T>& values) {
    out << "[";
    for (size_t i = 0; i < values.size(); ++i) {
        if (i) out << ", ";
        out << std::setprecision(12) << values[i];
    }
    out << "]";
}

static void writeStringArray(std::ostream& out, const vector<string>& values) {
    out << "[";
    for (size_t i = 0; i < values.size(); ++i) {
        if (i) out << ", ";
        out << jsonString(values[i]);
    }
    out << "]";
}

static void writeResult(const string& output, const Args& args, const vector<Detection>& detections,
                        const CalibrationResult& result, const cv::Size& imageSize, int inputCount) {
    std::ofstream out(output);
    require(out.good(), "Cannot write result file: " + output);
    vector<string> names = distortionNames(args.model);
    vector<double> distortion = flattenDistortion(result.distortion, names.size());
    vector<int> rejected;
    for (size_t i = 0; i < detections.size(); ++i) {
        if (std::find(result.indices.begin(), result.indices.end(), static_cast<int>(i)) == result.indices.end()) {
            rejected.push_back(static_cast<int>(i));
        }
    }

    out << std::fixed;
    out << "{\n";
    out << "  \"backend\": \"cpp\",\n";
    out << "  \"model\": " << jsonString(args.model) << ",\n";
    out << "  \"target_type\": " << jsonString(args.target) << ",\n";
    out << "  \"board\": {\"cols\": " << args.boardCols << ", \"rows\": " << args.boardRows
        << ", \"square_size\": " << std::setprecision(12) << args.squareSize << "},\n";
    out << "  \"image_size\": {\"width\": " << imageSize.width << ", \"height\": " << imageSize.height << "},\n";
    out << "  \"opencv_version\": " << jsonString(CV_VERSION) << ",\n";
    out << "  \"rms_reprojection_error\": " << std::setprecision(12) << result.rms << ",\n";
    out << "  \"camera_matrix\": [\n";
    for (int r = 0; r < 3; ++r) {
        out << "    [";
        for (int c = 0; c < 3; ++c) {
            if (c) out << ", ";
            out << std::setprecision(12) << result.cameraMatrix.at<double>(r, c);
        }
        out << "]" << (r < 2 ? "," : "") << "\n";
    }
    out << "  ],\n";
    out << "  \"distortion_coefficients\": ";
    writeNumberArray(out, distortion);
    out << ",\n";
    out << "  \"distortion_coefficient_names\": ";
    writeStringArray(out, names);
    out << ",\n";
    out << "  \"flags\": ";
    writeStringArray(out, result.flags);
    out << ",\n";
    out << "  \"frames\": {\n";
    out << "    \"input\": " << inputCount << ",\n";
    out << "    \"detected\": " << detections.size() << ",\n";
    out << "    \"used\": " << result.indices.size() << ",\n";
    out << "    \"rejected\": " << rejected.size() << ",\n";
    out << "    \"rejected_indices\": ";
    writeNumberArray(out, rejected);
    out << ",\n";
    out << "    \"per_view_reprojection_error\": ";
    writeNumberArray(out, result.perViewErrors);
    out << ",\n";
    out << "    \"used_views\": [\n";
    for (size_t i = 0; i < result.indices.size(); ++i) {
        const Detection& detection = detections[static_cast<size_t>(result.indices[i])];
        out << "      {\"index\": " << result.indices[i]
            << ", \"source\": " << jsonString(detection.source)
            << ", \"coverage\": " << std::setprecision(12) << detection.coverage
            << ", \"spread_x\": " << detection.spreadX
            << ", \"spread_y\": " << detection.spreadY
            << ", \"reprojection_error\": " << result.perViewErrors[i] << "}";
        if (i + 1 < result.indices.size()) out << ",";
        out << "\n";
    }
    out << "    ]\n";
    out << "  }\n";
    out << "}\n";
}

int main(int argc, char** argv) {
    try {
        Args args = parseArgs(argc, argv);
        vector<string> paths = readImageList(args.imageList);
        require(!paths.empty(), "No input images");

        vector<cv::Point3f> objectTemplate = buildObjectPoints(args);
        vector<Detection> detections;
        cv::Size imageSize;
        for (const string& path : paths) {
            Detection detection;
            if (detectTarget(path, args, objectTemplate, detection, imageSize)) {
                detections.push_back(detection);
            }
        }
        require(static_cast<int>(detections.size()) >= args.minFrames, "Not enough detected calibration frames");

        vector<int> all(detections.size());
        std::iota(all.begin(), all.end(), 0);
        CalibrationResult initial = runCalibration(detections, args, all, imageSize);
        vector<int> keepLocal = selectInliers(initial.perViewErrors, args.minFrames, args.outlierPercentile);
        CalibrationResult finalResult = initial;
        if (keepLocal.size() < all.size()) {
            finalResult = runCalibration(detections, args, keepLocal, imageSize);
        }
        writeResult(args.output, args, detections, finalResult, imageSize, static_cast<int>(paths.size()));
        return 0;
    } catch (const std::exception& exc) {
        std::cerr << exc.what() << "\n";
        return 2;
    }
}
