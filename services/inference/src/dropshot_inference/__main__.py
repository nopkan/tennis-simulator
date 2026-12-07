"""Inference service entry point: ``python -m dropshot_inference``.

    GET  /gpu              device, VRAM, torch/CUDA versions
    GET  /models           registered plugins and load state
    POST /infer/{name}     run a model (JSON in/out)
    bus  inference.<name>  same, via NATS request/reply
"""

from __future__ import annotations

import asyncio
from typing import Any

import torch
from fastapi import Body, HTTPException

from dropshot_platform.config import load_yaml
from dropshot_platform.service import DropShotService

from .registry import ModelPlugin, discover

svc = DropShotService("inference")
cfg = load_yaml("config/inference.yaml")
plugins = discover()
loaded: dict[str, ModelPlugin] = {}
gpu_lock = asyncio.Lock()


def pick_device() -> torch.device:
    wanted = str(cfg.get("device", "auto"))
    if wanted == "auto":
        return torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    return torch.device(wanted)


device = pick_device()


def gpu_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "torch": torch.__version__,
        "cuda_build": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "device": str(device),
    }
    if device.type == "cuda":
        props = torch.cuda.get_device_properties(device)
        free, total = torch.cuda.mem_get_info(device)
        info |= {
            "name": props.name,
            "capability": f"{props.major}.{props.minor}",
            "vram_total_gb": round(total / 2**30, 2),
            "vram_free_gb": round(free / 2**30, 2),
            "vram_allocated_by_service_gb": round(torch.cuda.memory_allocated(device) / 2**30, 3),
            "max_vram_fraction": cfg.get("max_vram_fraction"),
        }
    return info


async def get_model(name: str) -> ModelPlugin:
    if name not in plugins:
        raise HTTPException(status_code=404, detail=f"unknown model '{name}' (known: {sorted(plugins)})")
    if name not in loaded:
        model = plugins[name](device)
        await asyncio.to_thread(model.load)
        loaded[name] = model
        svc.details["loaded_models"] = sorted(loaded)
    return loaded[name]


async def run_model(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    model = await get_model(name)
    async with gpu_lock:
        return await asyncio.to_thread(model.infer, payload)


@svc.on_startup
async def startup(bus) -> None:
    if device.type == "cuda":
        fraction = float(cfg.get("max_vram_fraction", 0.5))
        torch.cuda.set_per_process_memory_fraction(fraction, device)
    else:
        svc.status = "degraded"
    svc.details = {k: v for k, v in gpu_info().items() if k in ("device", "name", "torch", "cuda_build")}
    for name in cfg.get("preload", []):
        await get_model(name)

    async def on_request(subject: str, data: dict[str, Any], msg) -> None:
        name = subject.split(".", 1)[1]
        try:
            result = await run_model(name, data)
            await bus.reply(msg, {"ok": True, "result": result})
        except HTTPException as exc:
            await bus.reply(msg, {"ok": False, "error": exc.detail})
        except Exception as exc:  # noqa: BLE001
            await bus.reply(msg, {"ok": False, "error": repr(exc)})

    await bus.subscribe_raw("inference.*", on_request)


@svc.app.get("/gpu")
async def gpu() -> dict[str, Any]:
    return gpu_info()


@svc.app.get("/models")
async def models() -> list[dict[str, Any]]:
    return [
        {"name": n, "description": cls.description, "loaded": n in loaded} for n, cls in sorted(plugins.items())
    ]


@svc.app.post("/infer/{name}")
async def infer(name: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return await run_model(name, payload)


if __name__ == "__main__":
    svc.run()
