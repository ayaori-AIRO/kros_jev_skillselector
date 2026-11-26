"""Choose a shelf action from a SAM 3 observation using TypeSafe Jev."""
import argparse
import json
import os
from pathlib import Path

import requests


def decide(observation):
    criteria = {
        "move_box": "A box obstructs the approach to the blue block.",
        "grasp_block": "The blue block is identified and the approach appears clear.",
        "inspect": "The target, obstacle, or clearance is uncertain.",
    }
    return ask_choice(observation, "Choose the next action to retrieve a blue block from the shelf.", criteria)


def ask_choice(observation, instructions, criteria, model="jev-latest"):
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        raise ValueError("Load TYPESAFE_API_KEY from .env before running Jev.")
    payload = {
        "model": model,
        "state": json.dumps(observation),
        "questions": {"action": {
            "type": "choice",
            "instructions": instructions,
            "criteria": criteria,
        }},
    }
    response = requests.post("https://api.typesafe.ai/v1/systemone", json=payload,
                             headers={"Authorization": f"Bearer {key}"},
                             timeout=60, allow_redirects=False)
    response.raise_for_status()
    action = response.json()["answers"]["action"]["choice"]
    if action not in criteria:
        raise ValueError("Unexpected Jev choice")
    return action


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation", type=Path)
    args = parser.parse_args()
    print(decide(json.loads(args.observation.read_text())))
