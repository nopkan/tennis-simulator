"""Proves the CUDA stack works end to end and gives a rough throughput number."""

from __future__ import annotations

import time
from typing import Any

import torch

from ..registry import ModelPlugin, register


@register
class GpuSelfTest(ModelPlugin):
    name = "gpu-selftest"
    description = "FP16 matmul benchmark on the active device"

    def load(self) -> None:
        self.a = torch.randn(4096, 4096, device=self.device, dtype=torch.float16)
        self.b = torch.randn(4096, 4096, device=self.device, dtype=torch.float16)
        # Warm up: the first CUDA matmul pays for context creation, cuBLAS init and kernel loading.
        for _ in range(3):
            _ = self.a @ self.b
        if self.device.type == "cuda":
            torch.cuda.synchronize()

    def infer(self, payload: dict[str, Any]) -> dict[str, Any]:
        iters = int(payload.get("iterations", 20))
        is_cuda = self.device.type == "cuda"
        if is_cuda:
            torch.cuda.synchronize()
        start = time.perf_counter()
        for _ in range(iters):
            c = self.a @ self.b
        if is_cuda:
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        flops = 2 * 4096**3 * iters
        return {
            "device": str(self.device),
            "iterations": iters,
            "seconds": round(elapsed, 4),
            "tflops": round(flops / elapsed / 1e12, 2),
            "checksum": float(c[0, 0].float().item()),
        }
