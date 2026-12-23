"""CatVTON (masked and mask-free) adapted for AMD's ROCm PyTorch on Windows.

- accelerate's load_checkpoint_in_model goes through torch.distributed.checkpoint on torch>=2.7,
  and the ROCm Windows build ships without torch.distributed. The try-on weights are a single
  safetensors file, so load them straight into the attention modules instead.
- CatVTON's AutoMasker combines DensePose (detectron2, compiled CUDA ops: no Windows/ROCm build)
  with two SCHP human parsers (plain PyTorch). SchpMasker keeps CatVTON's mask rules but derives
  the coarse body-part map they need from the parsers instead of DensePose.
"""
import os
import sys
import types

# RDNA4 (gfx1200) only gets fused flash / memory-efficient attention through AOTriton's
# "experimental" switch. Must be set before torch loads.
os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402
import numpy as np  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
from safetensors.torch import load_file  # noqa: E402

sys.path.insert(0, os.getenv("CATVTON_DIR", r"E:\ai\CatVTON"))
# model.cloth_masker imports model.DensePose, which imports detectron2. Stand in an empty module.
sys.modules.setdefault("model.DensePose", types.SimpleNamespace(DensePose=None))
from model.cloth_masker import ATR_MAPPING, LIP_MAPPING, AutoMasker  # noqa: E402
from model.pipeline import CatVTONPipeline, CatVTONPix2PixPipeline  # noqa: E402
from model.SCHP import SCHP  # noqa: E402
from utils import resize_and_crop, resize_and_padding  # noqa: E402,F401  (re-exported)


# Without a fused kernel SDPA falls back to the plain math kernel and materialises the full score
# matrix: at 1024x768 CatVTON attends over 24,576 tokens, which wants ~36 GB. In that case slice
# the queries (same result, bounded memory, ~20x slower than the fused kernel).
_sdpa = F.scaled_dot_product_attention
SLICE_BYTES = float(os.getenv("TRYON_ATTN_SLICE_GB", "1.5")) * 1e9


def _sliced_sdpa(query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, scale=None, **kw):
    q_len, k_len = query.shape[-2], key.shape[-2]
    batch_heads = query.numel() // (q_len * query.shape[-1])
    per_query_row = k_len * batch_heads * query.element_size()
    if attn_mask is not None or is_causal or q_len * per_query_row <= SLICE_BYTES:
        return _sdpa(query, key, value, attn_mask=attn_mask, dropout_p=dropout_p, is_causal=is_causal, scale=scale, **kw)
    step = max(128, int(SLICE_BYTES // per_query_row))
    out = torch.empty(*query.shape[:-1], value.shape[-1], dtype=query.dtype, device=query.device)
    for i in range(0, q_len, step):
        out[..., i:i + step, :] = _sdpa(query[..., i:i + step, :], key, value, dropout_p=dropout_p, scale=scale, **kw)
    return out


def _fused_attention_works():
    try:
        q = torch.zeros(1, 1, 64, 64, device="cuda", dtype=torch.bfloat16)
        with torch.nn.attention.sdpa_kernel([torch.nn.attention.SDPBackend.FLASH_ATTENTION,
                                             torch.nn.attention.SDPBackend.EFFICIENT_ATTENTION]):
            _sdpa(q, q, q)
        return True
    except RuntimeError:
        return False


FUSED_ATTENTION = torch.cuda.is_available() and _fused_attention_works()
if not FUSED_ATTENTION:
    F.scaled_dot_product_attention = _sliced_sdpa


VERSION_DIRS = {"mix": "mix-48k-1024", "vitonhd": "vitonhd-16k-512", "dresscode": "dresscode-16k-512"}


def _load_attention(pipe, attn_ckpt, version):
    version = VERSION_DIRS.get(version, version)
    root = attn_ckpt if os.path.exists(attn_ckpt) else snapshot_download(
        repo_id=attn_ckpt, allow_patterns=[f"{version}/attention/*"]
    )
    weights = load_file(os.path.join(root, version, "attention", "model.safetensors"))
    # The file holds the self-attention weights only; cross-attention layers are skipped by
    # CatVTON, so their keys are legitimately missing. Anything unexpected is a real mismatch.
    result = pipe.attn_modules.load_state_dict(weights, strict=False)
    if result.unexpected_keys or not weights:
        raise RuntimeError(f"CatVTON weights don't fit the UNet: {result.unexpected_keys[:5]}")


class LocalCatVTON(CatVTONPix2PixPipeline):
    """Mask-free: repaints the whole frame (person + garment in, person in new garment out)."""
    auto_attn_ckpt_load = _load_attention


class LocalCatVTONMasked(CatVTONPipeline):
    """Mask-based: inpaints only the garment region of the person photo."""
    auto_attn_ckpt_load = _load_attention


# DensePose fine-segmentation ids that CatVTON's mask rules read (see DENSE_INDEX_MAP).
_TORSO, _THIGH, _LEG, _BIG_ARM = 1, 7, 11, 15


def _parts(parsing, names, mapping):
    return np.isin(parsing, [mapping[n] for n in names if n in mapping])


class SchpMasker:
    """CatVTON's AutoMasker without DensePose: two SCHP parsers (ATR + LIP) only.

    Loses one thing: DensePose told hands apart from arms, so hands inside the garment area
    can be repainted. Everything else (face, hair, bags, other garments) is protected as before.
    """

    def __init__(self, schp_dir, device="cuda"):
        self.atr = SCHP(os.path.join(schp_dir, "exp-schp-201908301523-atr.pth"), device)
        self.lip = SCHP(os.path.join(schp_dir, "exp-schp-201908261155-lip.pth"), device)

    @torch.no_grad()
    def __call__(self, person: Image.Image, cloth_type: str = "upper", blur: int = 9) -> Image.Image:
        atr = np.array(self.atr(person))
        lip = np.array(self.lip(person))
        # A coarse stand-in for DensePose's body-part map: where the garment-bearing body parts are.
        body = np.zeros_like(lip)
        either = lambda names: _parts(atr, names, ATR_MAPPING) | _parts(lip, names, LIP_MAPPING)  # noqa: E731
        body[either(["Upper-clothes", "Coat", "Dress", "Jumpsuits", "Scarf"])] = _TORSO
        body[either(["Left-arm", "Right-arm"])] = _BIG_ARM
        body[either(["Pants", "Skirt"])] = _THIGH
        body[either(["Left-leg", "Right-leg"])] = _LEG
        mask = AutoMasker.cloth_agnostic_mask(Image.fromarray(body), Image.fromarray(lip), Image.fromarray(atr),
                                              part=cloth_type)
        return mask.filter(ImageFilter.GaussianBlur(blur)) if blur else mask


def composite(result: Image.Image, person: Image.Image, mask: Image.Image) -> Image.Image:
    """Keep the original photo's pixels outside the (soft) garment mask."""
    return Image.composite(result, person, mask.convert("L").resize(result.size))


class CatVTONTryOn:
    default_steps = 30
    size = (768, 1024)

    def __init__(self, mode: str):
        self.mode = mode
        dtype = torch.bfloat16 if os.getenv("TRYON_DTYPE", "bf16") == "bf16" else torch.float16
        common = dict(weight_dtype=dtype, device="cuda", skip_safety_check=True, use_tf32=False)
        self.masker = None
        if mode != "maskfree":
            repo = snapshot_download("zhengchong/CatVTON", allow_patterns=["mix-48k-1024/attention/*", "SCHP/*"])
            self.masker = SchpMasker(os.path.join(repo, "SCHP"))
        if mode == "masked":
            self.pipe = LocalCatVTONMasked(base_ckpt="booksforcharlie/stable-diffusion-inpainting", attn_ckpt=repo,
                                           attn_ckpt_version="mix", **common)
        else:
            self.pipe = LocalCatVTON(base_ckpt="timbrooks/instruct-pix2pix", attn_ckpt="zhengchong/CatVTON-MaskFree",
                                     attn_ckpt_version="mix-48k-1024", **common)

    def warm_up(self):
        blank = Image.new("RGB", self.size, "white")
        self(blank, blank, "upper", 2, None)

    def __call__(self, person: Image.Image, garment: Image.Image, cloth_type: str, steps: int, seed: int | None) -> Image.Image:
        person, garment = resize_and_crop(person, self.size), resize_and_padding(garment, self.size)
        gen = torch.Generator(device="cuda").manual_seed(seed) if seed is not None else None
        kw = dict(image=person, condition_image=garment, num_inference_steps=steps, guidance_scale=2.5,
                  height=self.size[1], width=self.size[0], generator=gen)
        if self.masker is None:
            return self.pipe(**kw)[0]
        mask = self.masker(person, cloth_type)
        if self.mode == "masked":
            kw["mask"] = mask
        return composite(self.pipe(**kw)[0], person, mask)
