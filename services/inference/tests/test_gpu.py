import pytest
import torch

from dropshot_inference.registry import discover


def test_selftest_plugin_registered():
    assert "gpu-selftest" in discover()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_cuda_runs_on_blackwell():
    props = torch.cuda.get_device_properties(0)
    assert props.major >= 12, f"expected Blackwell (sm_120+), got {props.major}.{props.minor}"
    plugin = discover()["gpu-selftest"](torch.device("cuda:0"))
    plugin.load()
    out = plugin.infer({"iterations": 5})
    assert out["device"] == "cuda:0" and out["tflops"] > 1
