"""Exercise actual FFmpeg/Pillow capture pipeline using a synthetic camera source."""
import io
import json
import time
from unittest.mock import patch
from PIL import Image
from nexus.vision.local import LocalVision, VisionError
from nexus.config.settings import Settings


def main():
    service = LocalVision(Settings())
    actual_capture = service._capture
    for source, dark in (("testsrc2=size=1920x1080:rate=15", False),
                         ("color=black:size=1920x1080:rate=15", True)):
        def synthetic_capture(command, **kwargs):
            # Replace only the V4L2 input; keep real camera filters, encoding,
            # resource limits, image normalization and dark-frame detection.
            position = command.index("video4linux2")
            args = command[:position] + ["lavfi", "-i", source] + command[position + 3:]
            return actual_capture(args, **kwargs)
        started = time.monotonic()
        with patch.object(service, "_capture", side_effect=synthetic_capture):
            if dark:
                try:
                    service.camera(0)
                except VisionError as error:
                    assert "praticamente preta" in str(error)
                else:
                    raise AssertionError("Black photo accepted")
                print(json.dumps({"benchmark": "camera_black_rejection",
                                  "seconds": round(time.monotonic() - started, 3),
                                  "physical_webcam": False}), flush=True)
            else:
                photo = service.camera(0)
                with Image.open(io.BytesIO(photo)) as frame:
                    frame.load()
                    assert max(frame.size) <= service.resource_budget.vision_edge
                    assert frame.width > frame.height
                    print(json.dumps({"benchmark": "camera_synthetic_capture",
                                      "width": frame.width, "height": frame.height,
                                      "bytes": len(photo),
                                      "seconds": round(time.monotonic() - started, 3),
                                      "physical_webcam": False}), flush=True)
                photo = service.camera(0, preserve_text=True)
                with Image.open(io.BytesIO(photo)) as frame:
                    frame.load()
                    assert max(frame.size) == service.MODEL_IMAGE_EDGE
                    print(json.dumps({"benchmark": "camera_ocr_resolution",
                                      "width": frame.width, "height": frame.height,
                                      "physical_webcam": False}), flush=True)


if __name__ == "__main__":
    main()
