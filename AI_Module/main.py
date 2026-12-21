
from pathlib import Path
from ultralytics import YOLO
import cv2

# Get the AI_Module folder location
BASE_DIR = Path(__file__).resolve().parent

# Define input and output paths
image_path = BASE_DIR / "images" / "road.jpg"
output_dir = BASE_DIR / "outputs"
output_dir.mkdir(exist_ok=True)

# Check whether the input image exists
if not image_path.exists():
    raise FileNotFoundError(f"Image not found: {image_path}")

print("Loading YOLO model...")

# Load a lightweight pretrained YOLO model
model = YOLO("yolo11n.pt")

print("Running object detection...")

# Detect objects in the road image
results = model.predict(
    source=str(image_path),
    imgsz=416,
    conf=0.25,
    device="cpu"
)

# Draw detection boxes on the image
annotated_image = results[0].plot()

# Save the output image
output_path = output_dir / "detection.jpg"
cv2.imwrite(str(output_path), annotated_image)

print("Detection completed!")
print(f"Output saved at: {output_path}")
