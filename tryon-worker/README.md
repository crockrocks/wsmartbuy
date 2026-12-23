# Try-on worker

Virtual try-on for wsmartbuy, on my own GPU instead of a paid cloud endpoint.

- **Model:** [FASHN VTON 1.5](https://github.com/fashn-AI/fashn-vton-1.5) (972M parameters, mask-free, works
  directly on pixels). It replaced CatVTON after a side-by-side on this GPU: cleaner edges, readable
  logos, closer colours, and it keeps tattoos and most accessories. Output is at most 576x864, in the
  photo's own aspect ratio.
- **Hardware:** AMD RX 9060 XT (16 GB) through AMD's ROCm build of PyTorch for Windows. Docker Desktop
  can't pass an AMD GPU into a container, so this runs as a normal Windows process.
- **API:** `POST /jobs` (`person_image`, `garment_image`, optional `cloth_type`: `upper` (default), `lower` or
  `overall`) → `{id}`, `GET /jobs/{id}` → `IN_QUEUE | IN_PROGRESS | COMPLETED (+ result_image) | FAILED`, `GET /health`.
  Bearer token = `TRYON_TOKEN` from `../backend/.env`. One job on the GPU at a time, a short queue behind it,
  503 when the queue is full. A photo with no person in it fails straight away.
- **Licence:** FASHN VTON's code and weights are Apache-2.0. Its human parser follows NVIDIA's SegFormer
  licence, so check that before any commercial use. The CatVTON fallback is CC BY-NC-SA 4.0.

## Setup (once)

```powershell
py -3.12 -m venv .venv
$r = 'https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1'
.\.venv\Scripts\python -m pip install "$r/rocm_sdk_core-7.2.1-py3-none-win_amd64.whl" "$r/rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl" "$r/rocm-7.2.1.tar.gz" "$r/torch-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl" "$r/torchvision-0.24.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl"
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pip install --no-deps -r requirements-fashn.txt
git clone https://huggingface.co/spaces/zhengchong/CatVTON E:\ai\CatVTON   # only for the CatVTON fallback (CATVTON_DIR)
```

FASHN's weights (about 2.3 GB) download to `FASHN_DIR` (default `E:\ai\fashn-vton-1.5`) on first start.

## Run

`..\..\..\previews\preview.ps1 up` starts it with the previews. On its own: `.\start.ps1` (127.0.0.1:7861).

| Setting | Default | Meaning |
| --- | --- | --- |
| `TRYON_MODE` | `fashn` | `hybrid`, `masked` or `maskfree` switch back to CatVTON |
| `TRYON_STEPS` | 20 (CatVTON 30) | More steps are slower; 30 looked the same as 20 with FASHN |
| `TRYON_MAX_QUEUE` | 4 | Jobs waiting before callers get 503 |

## Performance on the RX 9060 XT (bf16)

| | Time per image | Peak VRAM |
| --- | --- | --- |
| FASHN VTON 1.5, 20 steps | about 23 s | 4.2 GB |
| CatVTON hybrid, 30 steps | about 26 s | 10.7 GB |

- The worker loads and warms up in 15-25 s.
- Fused attention on RDNA4 needs `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`, which `server.py` sets.
- FASHN's pose detector runs on the CPU, because its GPU path is CUDA-only.

## Known limits

- Garment photos picked from the shop are Google Shopping thumbnails (roughly 200-420 px wide), and Google
  doesn't serve larger ones. Uploading the full product photo keeps small logos and prints sharper.
- On cluttered photos (bags, arms over things) straps or hair next to the garment can disappear, and dark
  colours can come out darker than they are.

## CatVTON fallback

- `hybrid`: mask-free CatVTON, then everything outside the garment mask is pasted back from the photo.
  Leaves a soft halo around the garment.
- `masked`: only repaints the garment region, but drifted colours here (navy → grey), in bf16 and fp32 alike.
- `maskfree`: raw output, which can redraw hands, bags and the background.
- Its masks come from two SCHP parsers instead of CatVTON's usual DensePose, so hands inside the garment area
  aren't protected.
- The build has no `torch.distributed`, so `catvton_local.py` loads the weights directly, not through accelerate.
  The first run on a new machine spends several minutes tuning convolution kernels (cached in `%USERPROFILE%\.miopen`).
