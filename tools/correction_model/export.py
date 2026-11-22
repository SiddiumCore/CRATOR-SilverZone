"""Export a training checkpoint (.pt) to ONNX: export.py <model.pt> <model.onnx>."""
import sys, json, os, torch
sys.path.insert(0, '.')
from net import Net, export
cfg = json.loads(os.environ.get("CORRECTION_NET", '{"c": 32, "half": 24, "fine": true}'))
m = Net(**cfg); m.load_state_dict(torch.load(sys.argv[1], map_location='cpu')); export(m, sys.argv[2]); print('ok', sys.argv[2])
