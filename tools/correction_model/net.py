"""The correction segmenter: a small fully convolutional net, writing logit per 4 x 4 pixel cell."""
import torch
from torch import nn


class Block(nn.Module):
    def __init__(self, c, d):
        super().__init__()
        self.dw = nn.Conv2d(c, c, 3, padding=d, dilation=d, groups=c, bias=False)
        self.pw = nn.Conv2d(c, c, 1, bias=False)
        self.bn = nn.BatchNorm2d(c)

    def forward(self, x):
        return torch.relu(x + self.bn(self.pw(self.dw(x))))


class Net(nn.Module):
    def __init__(self, c=24, half=16, dil=(1, 2, 4, 8, 1, 2), cin=4, fine=False):
        super().__init__()
        self.s1 = nn.Sequential(nn.Conv2d(cin, half, 2, stride=2, bias=False), nn.BatchNorm2d(half), nn.ReLU())
        self.s1b = (nn.Sequential(nn.Conv2d(half, half, 3, padding=1, groups=half, bias=False), nn.Conv2d(half, half, 1, bias=False),
                                  nn.BatchNorm2d(half), nn.ReLU()) if fine else nn.Identity())
        self.s2 = nn.Sequential(nn.Conv2d(half, c, 2, stride=2, bias=False), nn.BatchNorm2d(c), nn.ReLU())
        self.blocks = nn.Sequential(*[Block(c, d) for d in dil])
        self.head = nn.Conv2d(c, 1, 1)

    def forward(self, x):
        return self.head(self.blocks(self.s2(self.s1b(self.s1(x * (1.0 / 255.0))))))


class Packed(nn.Module):
    """The net as shipped: input ``1 x H x W x 4`` uint8 (correction_marks.model_input), output logits per cell."""

    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, x):
        return self.net(x.permute(0, 3, 1, 2).float())


def export(model, path, cin=4):
    model = Packed(model.eval().cpu()).eval()
    dummy = torch.zeros(1, 64, 64, cin, dtype=torch.uint8)
    torch.onnx.export(model, dummy, str(path), input_names=["x"], output_names=["logit"], opset_version=13, dynamo=False,
                      dynamic_axes={"x": {1: "h", 2: "w"}, "logit": {2: "h4", 3: "w4"}})
