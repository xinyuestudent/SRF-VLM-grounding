# SRF-VLM Grounding:高光谱点目标检测模型 × VLM 的计数证据管线

> 姊妹仓库:[hsi-lidar-vlm-grounding](https://github.com/xinyuestudent/hsi-lidar-vlm-grounding)(HSI+LiDAR 融合分类 × VLM,占比证据路线)
> 本仓库:检测路线 —— **检测模型作感知专家,计数统计作文本证据**,VLM 负责类目推理与语言组织

## 这是什么

将高光谱点目标检测模型的输出接入 VLM 管线:检测模型对每个场景块输出目标计数与类别(确定性计算),以**文本统计证据**注入 Qwen2.5-VL,使其在亚像素目标场景下完成类目判断与数量问答;事实层不由 VLM 重推导,保证结果可控。

- 感知专家:SRF-Net(论文在审,基于 Deformable Transformer 的高光谱微小目标检测网络)
- 基础底座:SpecDETR(公开,ISPRS P&RS / arXiv:2405.10148),自研改进版在 SPOD 上 bbox_mAP 0.737
- 推理层:Qwen2.5-VL-7B-Instruct(零样本,未微调)

## 结果(SPOD 8 类点目标,100 cubes,A/B 对照)

| 证据注入 | 类目 F1 | dominant acc | 计数 MAE | 计数容差命中率 | JSON 率 |
|---|---|---|---|---|---|
| VLM 无证据(裸看渲染图) | 0.774 | 0.21 | 7.7 | 0.24 | 100% |
| **VLM + 检测计数证据** | **0.859** | **0.45(2.1×)** | **4.0(-48%)** | **0.65(2.7×)** | 100% |

逐条结果见 [`data/detection_grounding_results.json`](data/detection_grounding_results.json)。

## 核心发现

与分类线(姊妹仓库)结论一致:**感知事实由确定性模型给出、证据以文本数字注入,dominant/计数不由 VLM 重推导**——证据质量足够高时,VLM 与证据完全一致;图像化证据面板(把分类图当第 4 通道喂给 VLM)在同架构下失败,证据必须进 VLM 的母语模态。

## 复现

```bash
# 1) 外部依赖:SpecDETR 公开仓库 + SPOD 数据集(30 波段 8 类点目标)
#    https://github.com/<specdetr-repo> ;SPOD 见 SpecDETR README
# 2) 推理(⚠️ 必须用与 checkpoint 配对的运行时 config——
#    默认 config 缺少改进模块会静默丢权重、mAP 归零):
bash scripts/run_v03_test.sh   # 包装 test.py --dataset SPOD --checkpoint <fusion ckpt>
#    → work_dirs/SpecDETR/SPOD/SpecDETR.pkl
# 3) 渲染 128×128×30 cube → HSI-only 三联面板(假彩色|PCA|均值亮度)
python scripts/render_spod.py --test-dir <SPOD>/test --ann <SPOD>/annotations/test.json \
    --out data/tiles_spod
# 4) VLM 计数证据 A/B 评测(5090/4090 单卡,~2.5 min)
python scripts/detection_grounding_eval.py --n 100
```

脚本内的 `/root/...` 绝对路径按你的部署位置调整;`detection_grounding_eval.py` 的 pkl 路径常量 `PKL` 指向第 2 步的输出。

## ROS2 集成(SRF-on-ROS2)

检测模型作为 ROS2 感知节点的最简实现(推理服务化,VM 零深度学习依赖):

```
VM (ROS2 Jazzy)                                  云端 GPU 实例
├─ hsi_sim_pub   SPOD cube 回放 → /hsi/image_raw (32FC30) + /hsi/frame_idx
├─ srf_detector  frame_idx → HTTP /infer → /srf/detections (String JSON: 计数/类别/框/分数)
└─ tunnel_fwd.py paramiko 隧道(VM:18020 → 云端:8020),推理跑在云端已配对环境中
```

- 实测:端到端单帧往返 **0.16s**(tunnel + GPU 推理);节点以 `systemd --user` 常驻(ssh 断开不死)
- 诚实边界:Gazebo 无 HSI 相机,感知输入用 SPOD cube 回放源(接口与未来真实 HSI 相机一致)
- 启动与观察命令:`ros2/launch_all.sh`

## 目录

```
ros2/     specdetr_service.py(推理服务) srf_ros2_node.py(双角色节点) tunnel_fwd.py(隧道) launch_all.sh
scripts/  render_spod.py(渲染) detection_grounding_eval.py(A/B 评测+判分) run_v03_test.sh(推理包装)
data/     detection_grounding_results.json(逐条结果)
```

License:MIT。SRF-Net 方法细节以论文正式发表版为准。
