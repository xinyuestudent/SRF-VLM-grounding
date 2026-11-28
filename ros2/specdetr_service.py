#!/usr/bin/env python
"""SpecDETR 推理服务(CPU 模式):加载模型一次,按测试集索引推理。

端点:
  GET  /health          → {model, n_test, device}
  GET  /infer?idx=N     → 对测试集第 N 个 cube 推理 → {counts, classes, boxes, scores, latency}
约定: idx 对应 annotations/test.json 的 images 顺序(与 VM 回放节点一致)。
运行: nohup python specdetr_service.py > /root/specdetr_svc.log 2>&1 &   (端口 8020)
"""
import json
import sys
import time

sys.path.insert(0, "/root/v03/SpecDETR_code")

import torch
from fastapi import FastAPI

CFG = "/root/v03/fusion_config/SpecDETR_SPOD_100e.py"
CKPT = "/root/v03/SPOD_fusion_ckpt/epoch_100.pth"
ANN = "/root/v03/SPOD_data/annotations/test.json"

app = FastAPI(title="SpecDETR inference service (CPU)")
_state = {}


def _load():
    from mmengine.config import Config
    from mmengine.runner import load_checkpoint
    from mmdet.registry import DATASETS, MODELS
    from mmdet.utils import register_all_modules  # 注册全部自定义模块(与 test.py 一致)

    register_all_modules(init_default_scope=True)
    cfg = Config.fromfile(CFG)
    model = MODELS.build(cfg.model)
    load_checkpoint(model, CKPT, map_location="cpu")
    _state["device"] = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(_state["device"]).eval()
    dataset = DATASETS.build(cfg.test_dataloader.dataset)
    _state["model"] = model
    _state["dataset"] = dataset
    _state["n"] = len(dataset)
    print(f"[svc] model loaded on {_state['device']}, n_test={len(dataset)}", flush=True)


@app.on_event("startup")
def startup():
    _load()


@app.get("/health")
def health():
    if "model" not in _state:
        return {"status": "loading"}
    return {"status": "ok", "device": _state["device"], "n_test": _state["n"]}


@app.get("/infer")
def infer(idx: int = 0):
    model, dataset = _state["model"], _state["dataset"]
    if not (0 <= idx < _state["n"]):
        return {"error": f"idx out of range 0..{_state['n']-1}"}
    item = dataset[idx]
    data = {"inputs": [item["inputs"]], "data_samples": [item["data_samples"]]}
    t0 = time.time()
    with torch.inference_mode():
        preds = model.test_step(data)
    dt = round(time.time() - t0, 2)
    inst = preds[0].pred_instances
    labels = inst.labels.cpu().tolist()
    scores = inst.scores.cpu().tolist()
    boxes = inst.bboxes.cpu().tolist()
    keep = [(int(l), float(s), [round(x, 1) for x in b])
            for l, s, b in zip(labels, scores, boxes)]
    counts = {}
    for l, s, b in keep:
        if s >= 0.05:
            counts[l + 1] = counts.get(l + 1, 0) + 1
    ann_name = json.load(open(ANN))["images"][idx]["file_name"]
    return {"idx": idx, "file": ann_name, "n_raw": len(labels),
            "counts_over_005": counts, "latency_s": dt,
            "detections": [{"class": int(l) + 1, "score": round(s, 3), "bbox": b}
                           for l, s, b in keep if s >= 0.05]}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8020)
