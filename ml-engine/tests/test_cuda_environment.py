import torch


def test_cuda_environment_and_tensor_execution() -> None:
    if torch.cuda.is_available():
        x = torch.randn((16, 384), device="cuda")
        y = torch.nn.functional.normalize(x, p=2, dim=1)
        assert y.device.type == "cuda"
        assert y.shape == (16, 384)
    else:
        x = torch.randn((16, 384), device="cpu")
        assert x.device.type == "cpu"
