"""Produce one SAM 3 observation per RGB frame, without reading action labels."""
import argparse
import json
import importlib
import os
from pathlib import Path

import numpy as np
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument("cases", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--checkpoint", default="facebook/sam3")
prompts = {
    "doorway": ("door", "sign", "green circle", "red cross"),
    "shelf": ("blue block", "cardboard box", "shelf"),
    "corridor": ("chair", "door", "dashed line"),
}
parser.add_argument("--scene", choices=prompts, default="doorway")
parser.add_argument("--jev", metavar="MODULE:FUNCTION", help="Print the action returned for each observation")
parser.add_argument("--backend", choices=("local", "fal"), default="local")
parser.add_argument("--prompts", nargs="+", help="Override the scene's default text prompts")
args = parser.parse_args()
paths = sorted(args.cases.glob("*.png"))
if not paths:
    parser.error(f"No PNG frames in {args.cases}")
decide = None
if args.jev:
    module, function = args.jev.split(":")
    decide = getattr(importlib.import_module(module), function)
if args.backend == "fal":
    from fal_segment import detect
    api_key = os.environ.get("FAL_KEY")
    if not api_key:
        parser.error("Set FAL_KEY in this terminal before using --backend fal")
else:
    import torch
    from transformers import Sam3Model, Sam3Processor

    processor = Sam3Processor.from_pretrained(args.checkpoint)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = Sam3Model.from_pretrained(args.checkpoint).eval().to(device)

    def local_masks(image, prompt):
        inputs = processor(images=image, text=prompt, return_tensors="pt").to(device)
        with torch.inference_mode():
            outputs = model(**inputs)
        result = processor.post_process_instance_segmentation(
            outputs, threshold=0.5, mask_threshold=0.5,
            target_sizes=[(image.height, image.width)]
        )[0]
        for mask, box, score in zip(result["masks"],result["boxes"],result["scores"]):
            pixels = mask.squeeze().detach().cpu().numpy().astype(bool)
            yield pixels, box.tolist(), score.item()

args.out.mkdir(parents=True, exist_ok=True)
for path in paths:
    image = Image.open(path).convert("RGB")
    objects = []
    for prompt in args.prompts or prompts[args.scene]:
        if args.backend == "fal":
            detections = detect(path, prompt, image.size, api_key)
        else:
            detections = local_masks(image, prompt)
        for pixels, box, score in detections:
            if not pixels.any():
                continue
            fname = f"{path.stem}_{len(objects)}.png"
            Image.fromarray(pixels).save(args.out/fname)
            objects.append(dict(prompt=prompt, box_xyxy=box, score=score,
                                area_px=int(pixels.sum()), mean_rgb=np.asarray(image)[pixels].mean(0).tolist(),
                                mask_file=fname))
    observation = dict(size=image.size, objects=objects)
    (args.out/(path.stem+".json")).write_text(json.dumps(observation))
    if decide is not None:
        print(json.dumps({"frame": path.name, "action": decide(observation)}, ensure_ascii=False))
