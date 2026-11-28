#!/usr/bin/env bash
# SRF-on-ROS2 一键启动(云端推理服务 + VM 双节点)
# 前置: 云端实例(5090)已开且 v03 资产在 /root/v03; VM 可出公网
#
# 云端(5090): 推理服务 :8020 (CPU/GPU 均可, GPU ~1s/cube)
#   nohup /root/run_specdetr_svc.sh > /root/specdetr_svc.log 2>&1 &
#
# VM(ROS2 Jazzy):
#   pip3 install --user --break-system-packages paramiko
#   nohup python3 tunnel_fwd.py > tunnel.log 2>&1 &          # 隧道 18020→云端8020
#   systemctl --user reset-failed srf_sim srf_detect 2>/dev/null
#   systemd-run --user --unit=srf_sim /bin/bash -c \
#     'source /opt/ros/jazzy/setup.bash && exec python3 /home/robot/spod_demo/srf_ros2_node.py --role sim'
#   systemd-run --user --unit=srf_detect /bin/bash -c \
#     'source /opt/ros/jazzy/setup.bash && exec python3 /home/robot/spod_demo/srf_ros2_node.py --role detect'
#
# 观察:
#   ros2 topic echo /srf/detections --once
#   journalctl --user -u srf_detect -n 5
#
# 停止:
#   systemctl --user stop srf_sim srf_detect; pkill -f tunnel_fwd.py; pkill -f specdetr_service.py
