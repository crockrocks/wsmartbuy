"""FASHN VTON 1.5 (https://github.com/fashn-AI/fashn-vton-1.5) on AMD's ROCm PyTorch for Windows.

Mask-free and works directly on pixels, so there is no mask edge to blend and small print survives.
Output is at most 576x864, in the person photo's own aspect ratio.
"""
import os
import random

import numpy as np
from fashn_human_parser import LABELS_TO_IDS
from fashn_vton import TryOnPipeline
from fashn_vton.dwpose import DWposeDetector
from huggingface_hub import hf_hub_download
from PIL import Image

WEIGHTS_DIR = os.getenv("FASHN_DIR", r"E:\ai\fashn-vton-1.5")
CATEGORY = {"upper": "tops", "lower": "bottoms", "overall": "one-pieces"}
BODY = ("face", "hair", "arms", "hands", "legs", "torso")
MIN_BODY = 0.005  # share of pixels; product shots of just the garment measured 0.000, worn ones 0.013+


def _fetch_weights():
    for repo, folder, files in (("fashn-ai/fashn-vton-1.5", "", ["model.safetensors"]),
                                ("fashn-ai/DWPose", "dwpose", ["yolox_l.onnx", "dw-ll_ucoco_384.onnx"])):
        target = os.path.join(WEIGHTS_DIR, folder)
        for name in files:
            if not os.path.exists(os.path.join(target, name)):
                hf_hub_download(repo, name, local_dir=target)


class _Pipeline(TryOnPipeline):
    def _setup_pose_model(self):
        # Upstream asks onnxruntime for CUDA, which an AMD card doesn't have. On CPU it takes about a second.
        self.pose_model = DWposeDetector(checkpoints_dir=os.path.join(self.weights_dir, "dwpose"), device="cpu")


class FashnTryOn:
    default_steps = 20  # looked the same as 30 in our side-by-side, a third faster

    def __init__(self):
        _fetch_weights()
        self.pipe = _Pipeline(weights_dir=WEIGHTS_DIR)

    def _shows(self, image: Image.Image, labels: tuple[str, ...]) -> bool:
        ids = [LABELS_TO_IDS[k] for k in labels]
        return np.isin(self.pipe.hp_model.predict(np.array(image)), ids).mean() > MIN_BODY

    def warm_up(self):
        blank = Image.new("RGB", (576, 864), "white")
        self.pipe(blank, blank, category="tops", garment_photo_type="flat-lay", num_timesteps=2)

    def __call__(self, person: Image.Image, garment: Image.Image, cloth_type: str, steps: int, seed: int | None) -> Image.Image:
        # Feet don't count here: the parser labels a photo of just a shoe "feet".
        if not self._shows(person, BODY):
            raise ValueError("no person found in the photo")
        # Feet do count here: worn trousers are often cropped to legs and toes.
        worn = self._shows(garment, BODY + ("feet",))
        return self.pipe(
            person, garment, category=CATEGORY[cloth_type], num_timesteps=steps,
            garment_photo_type="model" if worn else "flat-lay",
            seed=random.randrange(2**31) if seed is None else seed,
        ).images[0]
