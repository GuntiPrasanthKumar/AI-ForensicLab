import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from PIL import Image

try:
    from benchmark.scripts.dataset_generator import populate_all_datasets, HUMAN_CATEGORIES, AI_CATEGORIES
except (ImportError, ModuleNotFoundError):
    from .dataset_generator import populate_all_datasets, HUMAN_CATEGORIES, AI_CATEGORIES

logger = logging.getLogger("DatasetManager")


class DatasetManager:
    """
    Coordinates dataset generation, image validation, metadata extraction,
    and structured JSON index generation for the active benchmark suite.
    """

    def __init__(self, dataset_dir: Optional[str | Path] = None, output_index_path: Optional[str | Path] = None):
        base_dir = Path(__file__).resolve().parent.parent
        self.dataset_dir = Path(dataset_dir).resolve() if dataset_dir else (base_dir / "datasets")
        self.output_index_path = Path(output_index_path).resolve() if output_index_path else (base_dir / "reports" / "dataset_index.json")

    def populate(self, samples_per_category: int = 3):
        """Populates benchmark datasets with representative test images."""
        populate_all_datasets(samples_per_category)

    def build_index(self) -> Dict[str, Any]:
        """
        Scans, validates, and indexes all images in the active dataset directory.
        """
        if not self.dataset_dir.exists():
            logger.info(f"Dataset dir {self.dataset_dir} does not exist. Populating...")
            self.populate()

        images: List[Dict[str, Any]] = []
        human_count = 0
        ai_count = 0
        mixed_count = 0
        valid_count = 0
        invalid_count = 0

        for root, _, files in os.walk(self.dataset_dir):
            for file in files:
                if not file.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                    continue
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, self.dataset_dir)
                parts = Path(rel_path).parts

                label = "unknown"
                source = "unknown"
                if len(parts) >= 2:
                    label = parts[0]  # "human", "ai", "mixed"
                    source = parts[1]
                elif len(parts) == 1:
                    label = parts[0]

                if label == "human":
                    human_count += 1
                elif label == "ai":
                    ai_count += 1
                else:
                    mixed_count += 1

                # Validate image
                is_valid = True
                invalid_reason = None
                width, height = 0, 0
                mode = ""
                try:
                    with Image.open(full_path) as img:
                        img.verify()
                    with Image.open(full_path) as img:
                        width, height = img.size
                        mode = img.mode
                    valid_count += 1
                except Exception as e:
                    is_valid = False
                    invalid_reason = str(e)
                    invalid_count += 1

                rec = {
                    "id": f"img_{len(images) + 1:05d}",
                    "path": rel_path.replace("\\", "/"),
                    "filename": file,
                    "label": label,
                    "source": source,
                    "width": width,
                    "height": height,
                    "mode": mode,
                    "valid": is_valid,
                    "invalid_reason": invalid_reason,
                    "size_bytes": os.path.getsize(full_path) if os.path.exists(full_path) else 0
                }
                images.append(rec)

        summary = {
            "total_images": len(images),
            "valid_images": valid_count,
            "invalid_images": invalid_count,
            "human_images": human_count,
            "ai_images": ai_count,
            "mixed_images": mixed_count,
            "dataset_root": str(self.dataset_dir)
        }

        return {
            "summary": summary,
            "images": images
        }

    def save_index(self, index_data: Dict[str, Any], output_path: Optional[str | Path] = None) -> Path:
        """Saves structured index JSON to disk."""
        target = Path(output_path).resolve() if output_path else self.output_index_path
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(index_data, f, indent=2, ensure_ascii=False)
        return target

    def process(self) -> Dict[str, Any]:
        """Executes indexing pipeline and writes the index file."""
        index_data = self.build_index()
        self.save_index(index_data)
        return index_data


def main():
    manager = DatasetManager()
    manager.process()


if __name__ == "__main__":
    main()
