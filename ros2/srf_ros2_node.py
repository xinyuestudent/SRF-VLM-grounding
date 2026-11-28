#!/usr/bin/env python
"""SRF-on-ROS2:高光谱点目标检测的 ROS2 感知链路(最简实现)。

  传感:  hsi_sim_pub  把 SPOD test cube 回放为 /hsi/image_raw (sensor_msgs/Image, 32FC30)
                                 + /hsi/frame_idx (UInt32, 对应推理服务的测试集索引)
  推理+发布: srf_detector  订阅 frame_idx → POST 云端推理服务(/infer?idx) →
                           发布 /srf/detections (String JSON: 计数/类别/框/分数)

架构说明: 推理跑在云端 GPU 服务(5090:8020, mmenv 已通), VM 只承载 ROS2 话题与代理——
分布式 ROS2 标准用法; 未来换实时 HSI 相机只需替换 hsi_sim_pub 的数据源。

用法(VM, 需 source ROS2):
  python3 srf_ros2_node.py --role sim     # 终端 1
  python3 srf_ros2_node.py --role detect  # 终端 2
  ros2 topic echo /srf/detections         # 终端 3 观察输出
"""
import argparse
import base64
import glob
import json
import os

import numpy as np
import requests
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import UInt32, String

INFERENCE_URL = "http://127.0.0.1:18020/infer"  # 经 tunnel_fwd.py 的 paramiko 隧道到云端 5090
CUBE_DIR = "/home/robot/spod_demo/test"
ENCODE = "32FC30"  # 30 通道 float32 —— 未来 HSI 相机沿用同一 encoding


class HsiSimPub(Node):
    """传感: SPOD test cube → /hsi/image_raw + /hsi/frame_idx"""

    def __init__(self, cubes):
        super().__init__("hsi_sim_pub")
        self.cubes = cubes
        self.i = 0
        self.pub_img = self.create_publisher(Image, "/hsi/image_raw", 1)
        self.pub_idx = self.create_publisher(UInt32, "/hsi/frame_idx", 1)
        self.timer = self.create_timer(20.0, self.tick)  # 20s 一帧(给推理留时间)
        self.get_logger().info(f"sensor sim ready, {len(cubes)} cubes, 20s/frame")

    def tick(self):
        iid, cube = self.cubes[self.i % len(self.cubes)]
        self.i += 1
        msg = Image()
        msg.height, msg.width, msg.encoding = cube.shape[0], cube.shape[1], ENCODE
        msg.step = cube.shape[1] * 4 * cube.shape[2]
        msg.data = cube.astype(np.float32).tobytes()
        self.pub_img.publish(msg)
        idx = UInt32()
        idx.data = (self.i - 1) % len(self.cubes)  # 测试集排序位;cube 循环回放,与数据集排序一致
        self.pub_idx.publish(idx)
        self.get_logger().info(f"published cube {iid} as test-idx {idx.data}")


class SrfDetector(Node):
    """推理+发布: frame_idx → 云端 /infer → /srf/detections"""

    def __init__(self):
        super().__init__("srf_detector")
        self.sub_idx = self.create_subscription(UInt32, "/hsi/frame_idx", self.on_idx, 1)
        self.sub_img = self.create_subscription(Image, "/hsi/image_raw", self.on_img, 1)
        self.pub = self.create_publisher(String, "/srf/detections", 1)
        self.last_iid = None
        self.get_logger().info(f"detector ready, inference service = {INFERENCE_URL}")

    def on_img(self, msg):
        self.last_iid = f"{msg.height}x{msg.width}x{len(msg.encoding)}ch {len(msg.data)//1024}KB"  # 仅验证传感流

    def on_idx(self, msg):
        iid = msg.data
        self.get_logger().info(f"frame {iid} → remote inference ...")
        try:
            r = requests.get(INFERENCE_URL, params={"idx": iid}, timeout=120)
            det = r.json()
        except Exception as e:
            self.get_logger().error(f"inference failed: {e!r}")
            return
        out = {"frame_idx": iid, "file": det.get("file"),
               "counts": det.get("counts_over_005"),
               "detections": det.get("detections", [])[:10],
               "latency_s": det.get("latency_s")}
        msg_out = String()
        msg_out.data = json.dumps(out, ensure_ascii=False)
        self.pub.publish(msg_out)
        self.get_logger().info(f"detections published: {msg_out.data[:120]}...")


def load_cubes():
    """加载本地 cube(与推理服务的测试集顺序一致: 按 id 排序, idx=序号)。"""
    out = []
    for p in sorted(glob.glob(f"{CUBE_DIR}/*.npy")):
        iid = int(os.path.basename(p).split(".")[0])
        out.append((iid, np.load(p)))
    return out


def main():
    import os
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True, choices=["sim", "detect"])
    args = ap.parse_args()
    rclpy.init()
    if args.role == "sim":
        node = HsiSimPub(load_cubes())
    else:
        node = SrfDetector()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
