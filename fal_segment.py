"""Single-image text segmentation using the hosted fal SAM 3 model."""
import base64
import io

import numpy as np
import requests
from PIL import Image


def detect(path, prompt, size, api_key):
    payload = {
        "image_url": "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii"),
        "prompt": prompt, "apply_mask": False, "return_multiple_masks": True,
        "include_scores": True, "output_format": "png", "sync_mode": True,
    }
    response = requests.post(
        "https://fal.run/fal-ai/sam-3/image", json=payload,
        headers={"Authorization": "Key " + api_key}, timeout=(15, 180), allow_redirects=False,
    )
    response.raise_for_status()
    result = response.json()
    masks = result["masks"]
    scores = result.get("scores")
    if scores is None:
        scores = [item["score"] for item in result.get("metadata", [])]
    if len(scores) != len(masks):
        raise ValueError("fal returned inconsistent mask and score counts")
    for item, score in zip(masks, scores):
        url = item["url"]
        if url.startswith("data:"):
            raw = base64.b64decode(url.split(",", 1)[1], validate=True)
        elif url.startswith("https://"):
            download = requests.get(url, timeout=(15, 60))
            download.raise_for_status()
            raw = download.content
        else:
            raise ValueError("Unexpected mask URL from fal")
        with Image.open(io.BytesIO(raw)) as mask:
            if mask.size != size:
                raise ValueError(f"Mask dimensions {mask.size} differ from input {size}")
            pixels = np.asarray(mask.convert("L")) > 127
        y, x = np.nonzero(pixels)
        if x.size:
            box = [int(x.min()), int(y.min()), int(x.max()+1), int(y.max()+1)]
            yield pixels, box, float(score)
