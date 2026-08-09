cmake_minimum_required(VERSION 3.16)
project(calibration_cpp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs calib3d)

add_executable(calibration_cpp calibrator.cpp)
target_link_libraries(calibration_cpp PRIVATE ${OpenCV_LIBS})
target_compile_options(calibration_cpp PRIVATE -Wall -Wextra -Wpedantic)
