"""The words job postings use for skills, for lulu/tailor.py.

One line per skill: where it goes on the resume | the words that mean it, split by ";" | what else shows it.
All words of one skill mean the same thing, so the posting's own word may replace the resume's. "Shown by" is
other words on the resume that make it true ("PyTorch" and "CNN" show deep learning); never a guess: ROS2
doesn't show Nav2, and TensorFlow doesn't show PyTorch.
A word starting with = is matched with its capitals exactly. Tools that do similar things (GTSAM and Ceres) get a
line each: one must never stand in for the other.
"""
from __future__ import annotations

import re

RAW = """
Languages | C++; =CPP; C/C++ |
Languages | Python; Python3; Python 3 |
Languages | C~re:(?<![\\w+#/])C(?=\\s*(?:,|/|;|\\)|and C\\+\\+|or C\\+\\+))(?!\\+\\+); C programming; C language |
Languages | Java |
Languages | JavaScript |
Languages | TypeScript |
Languages | =Rust; Rust programming |
Languages | Golang; Go~re:(?<![\\w+#/])Go(?=\\s*(?:,|/|\\))) |
Languages | C# |
Languages | MATLAB |
Languages | Simulink |
Languages | =SQL |
Languages | Bash; shell scripting; shell scripts; Bash scripting |
Languages | R~re:(?<![\\w+#/])R(?=\\s*(?:,|/|\\)))(?! ?&) |
Languages | data structures; algorithms and data structures; data structures and algorithms |
Languages | object-oriented programming; object oriented programming; object-oriented design; =OOP |
Languages | HTML |
Languages | React; React.js; ReactJS |
Robotics | ROS2; ROS 2; ROS-2 |
Robotics | ROS~re:(?<![\\w+#.])ROS(?![\\w+#]|[ -]?2); Robot Operating System | ROS2
Robotics | MoveIt; MoveIt2; MoveIt 2 |
Robotics | OMPL; Open Motion Planning Library |
Robotics | Nav2; Navigation2; Navigation 2 |
Robotics | Gazebo |
Robotics | Isaac Sim; NVIDIA Isaac Sim |
Robotics | Isaac Lab |
Robotics | Isaac Gym |
Robotics | MuJoCo |
Robotics | PyBullet |
Robotics | Webots |
Robotics | RViz |
Robotics | Drake |
Robotics | simulation; robot simulation; simulation environments; simulators; simulator | Gazebo; Webots
Robotics | kinematics; robot kinematics; forward kinematics; inverse kinematics; forward and inverse kinematics; forward/inverse kinematics |
Robotics | robot dynamics; rigid body dynamics; rigid-body dynamics; Newton-Euler |
Robotics | motion planning; motion planners; motion planning algorithms | OMPL; RRT; PRM
Robotics | path planning; path-planning | RRT; PRM; shortest-path planning
Robotics | trajectory optimization; trajectory optimisation |
Robotics | trajectory planning; trajectory generation | trajectory optimization
Robotics | task and motion planning; task & motion planning; =TAMP |
Robotics | PDDL |
Robotics | behavior trees; behaviour trees; behavior tree |
Robotics | =MPC; model predictive control |
Robotics | =PID; PID control |
Robotics | controls; control systems; control theory; feedback control |
Robotics | manipulation; robotic manipulation; robot manipulation | MoveIt; 7-DOF arm
Robotics | robotic arms; robot arms; robotic arm; robot arm; manipulators | 7-DOF arm; 2-6 DOF arms
Robotics | grasping; grasp planning |
Robotics | navigation; autonomous navigation; robot navigation; mobile robot navigation |
Robotics | mobile robots; mobile robotics; =AMR; autonomous mobile robots |
Robotics | obstacle avoidance; collision avoidance |
Robotics | collision checking; collision detection |
Robotics | autonomous vehicles; autonomous driving; self-driving; self driving |
Robotics | =ADAS |
Robotics | human-robot interaction; human robot interaction; =HRI |
Robotics | reinforcement learning; =RL |
Robotics | imitation learning; behavior cloning; learning from demonstration |
Robotics | sim-to-real; sim2real |
Robotics | =UAV; drones; =UAVs; quadrotor |
Robotics | legged robots; legged locomotion |
Robotics | humanoid robots; humanoids; humanoid robotics |
Robotics | =PLC; PLC programming |
Perception & State Estimation | computer vision; machine vision | OpenCV; object detection
Perception & State Estimation | OpenCV |
Perception & State Estimation | object detection | YOLOv8; YOLO
Perception & State Estimation | =YOLO | YOLOv8
Perception & State Estimation | object tracking; multi-object tracking; multi object tracking; =MOT | ByteTrack
Perception & State Estimation | segmentation; image segmentation | lane segmentation
Perception & State Estimation | semantic segmentation |
Perception & State Estimation | instance segmentation |
Perception & State Estimation | optical flow | RAFT
Perception & State Estimation | depth estimation; monocular depth; stereo depth | Depth Anything
Perception & State Estimation | image processing | OpenCV
Perception & State Estimation | 3D reconstruction | COLMAP; NeRF
Perception & State Estimation | structure from motion; structure-from-motion; =SfM |
Perception & State Estimation | bundle adjustment |
Perception & State Estimation | camera calibration |
Perception & State Estimation | sensor calibration; extrinsic calibration |
Perception & State Estimation | multi-view geometry; multiple view geometry; projective geometry; epipolar geometry | COLMAP
Perception & State Estimation | =VIO; visual-inertial odometry; visual inertial odometry |
Perception & State Estimation | visual odometry; =VO | Visual-Inertial Odometry; VIO
Perception & State Estimation | state estimation; state estimator | Kalman filtering; EKF
Perception & State Estimation | Kalman filtering; Kalman filter; Kalman filters | EKF
Perception & State Estimation | =EKF; extended Kalman filter; extended Kalman filtering |
Perception & State Estimation | =UKF; unscented Kalman filter |
Perception & State Estimation | sensor fusion; multi-sensor fusion; multi-modal fusion |
Perception & State Estimation | localization; localisation; robot localization |
Perception & State Estimation | mapping; map building; occupancy grids | SLAM
Perception & State Estimation | =SLAM; simultaneous localization and mapping |
Perception & State Estimation | visual SLAM; vSLAM |
Perception & State Estimation | factor graphs; factor graph |
Perception & State Estimation | GTSAM |
Perception & State Estimation | pose graph optimization; pose-graph optimization; graph optimization |
Perception & State Estimation | Ceres; Ceres Solver |
Perception & State Estimation | g2o |
Perception & State Estimation | nonlinear optimization; non-linear optimization | bundle adjustment
Perception & State Estimation | point clouds; point cloud; point-cloud |
Perception & State Estimation | =PCL; Point Cloud Library |
Perception & State Estimation | Open3D |
Perception & State Estimation | =LiDAR; lidar; lidars |
Perception & State Estimation | radar |
Perception & State Estimation | =IMU; inertial measurement unit; =IMUs; inertial sensors |
Perception & State Estimation | =GPS; =GNSS |
Perception & State Estimation | perception; robot perception; robotic perception |
Perception & State Estimation | pose estimation; 6-DOF pose estimation; 6DoF pose estimation |
Perception & State Estimation | sensor integration |
ML & Tools | machine learning; =ML | PyTorch; TensorFlow; CNN; CNNs
ML & Tools | deep learning; neural networks; deep neural networks | PyTorch; CNN; CNNs
ML & Tools | PyTorch |
ML & Tools | TensorFlow |
ML & Tools | Keras |
ML & Tools | =JAX |
ML & Tools | scikit-learn; sklearn |
ML & Tools | NumPy |
ML & Tools | Pandas |
ML & Tools | convolutional neural networks; =CNN; =CNNs |
ML & Tools | transformers | ViT
ML & Tools | vision transformers; vision transformer; =ViT |
ML & Tools | =LSTM | Bi-LSTM
ML & Tools | recurrent neural networks; =RNN; =RNNs | LSTM; Bi-LSTM
ML & Tools | =NeRF; neural radiance fields |
ML & Tools | Gaussian splatting; 3DGS |
ML & Tools | =LLM; =LLMs; large language models |
ML & Tools | =VLM; =VLMs; vision-language models; vision language models |
ML & Tools | =VLA; vision-language-action |
ML & Tools | diffusion models |
ML & Tools | diffusion policy |
ML & Tools | generative AI; =GenAI |
ML & Tools | =CUDA; GPU programming; GPU acceleration |
ML & Tools | TensorRT |
ML & Tools | ONNX |
ML & Tools | synthetic data; synthetic data generation; synthetic datasets |
ML & Tools | Blender |
ML & Tools | Unity |
ML & Tools | Unreal Engine; Unreal |
ML & Tools | Linux |
ML & Tools | Ubuntu |
ML & Tools | Unix; UNIX | Linux
ML & Tools | Docker; containerization; containers |
ML & Tools | Kubernetes; =K8s |
ML & Tools | Git~re:\\bGit\\b(?!Hub|Lab) |
ML & Tools | version control; source control | Git; GitHub
ML & Tools | GitHub |
ML & Tools | GitLab |
ML & Tools | CMake |
ML & Tools | Bazel |
ML & Tools | CI/CD; continuous integration |
ML & Tools | Jenkins |
ML & Tools | GitHub Actions |
ML & Tools | unit testing; unit tests |
ML & Tools | pytest |
ML & Tools | GoogleTest; gtest |
ML & Tools | =AWS; Amazon Web Services |
ML & Tools | =GCP; Google Cloud |
ML & Tools | Azure |
ML & Tools | Jira |
ML & Tools | Eigen |
ML & Tools | multithreading; multi-threading; concurrency; multithreaded; multi-threaded |
ML & Tools | real-time systems; real time systems |
ML & Tools | =RTOS; FreeRTOS |
ML & Tools | data annotation; data labeling; dataset curation |
Hardware | NVIDIA Jetson; Jetson |
Hardware | Raspberry Pi |
Hardware | Arduino |
Hardware | ESP32 |
Hardware | microcontrollers; microcontroller; =MCU | ESP32; Arduino
Hardware | STM32 |
Hardware | embedded systems; embedded programming | ESP32; embedded control
Hardware | embedded software | embedded control
Hardware | firmware |
Hardware | =FPGA |
Hardware | Verilog |
Hardware | VHDL |
Hardware | =CAN bus; =CAN; CAN bus; CANbus |
Hardware | =I2C |
Hardware | =SPI |
Hardware | =UART |
Hardware | actuators; actuator |
Hardware | motor control |
Hardware | sensors |
Hardware | SolidWorks |
Hardware | Fusion 360 |
Hardware | =CAD |
Hardware | Onshape |
Hardware | CATIA |
Hardware | =PCB; PCB design |
Hardware | KiCad |
Hardware | Altium |
Hardware | 3D printing |
Hardware | hardware-software integration; hardware/software integration; hardware and software integration | hardware-software debugging
Hardware | hardware-in-the-loop; hardware in the loop |
Hardware | soldering |
Hardware | oscilloscope; oscilloscopes |
"""


class Skill:
    def __init__(self, line: str):
        group, words, shown = (x.strip() for x in re.split(r"\s\|(?:\s|$)", line))
        self.group, self.words, self.rx = group, [], []
        for w in (w.strip() for w in words.split("; ")):
            exact = w.startswith("=")
            w = w.lstrip("=")
            if "~re:" in w:                     # name~re:pattern, for words like C, R and Go
                name, _, rx = w.partition("~re:")
                self.rx.append(re.compile(rx))
                self.words.append(name)
            else:
                self.rx.append(word(w, exact))
                self.words.append(w)
        self.name = self.words[0]
        self.shown = [word(w.strip()) for w in shown.split(";") if w.strip()]

    def found(self, text: str) -> list[str]:
        """The words in this text that mean this skill, as the text writes them."""
        return [m.group(0) for rx in self.rx for m in rx.finditer(text)]


def word(w: str, exact: bool = False) -> re.Pattern:
    body = r"\s+".join(map(re.escape, w.split()))
    return re.compile(rf"(?<![\w+#.]){body}(?![\w+#])", 0 if exact else re.I)


SKILLS = [Skill(line) for line in RAW.strip().splitlines()]
# Cups_Y1106
