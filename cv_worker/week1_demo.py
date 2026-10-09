from pathlib import Path
from ultralytics import YOLO


def main():
    # Find project-d using this Python file's location.
    project_root = Path(__file__).resolve().parent.parent

    # Locate our input video.
    video_path = project_root / "videos" / "sample.mp4"

    if not video_path.is_file():
        raise FileNotFoundError(f"Video not found: {video_path}")

    # Load the pretrained model.
    # Downloads the weights automatically if they are missing.
    model = YOLO(str(project_root / "yolov8n.pt"))

    # Prepare video detection.
    results = model.predict(
        source=str(video_path),
        device=0,
        imgsz=640,
        rect=False,
        conf=0.25,
        save=True,
        stream=True,
        project=str(project_root / "outputs" / "week1"),
        name="demo",
    )

    # Process the video one frame at a time.
    frame_count = 0
    for result in results:
        frame_count += 1

    print(f"Finished processing {frame_count} frames.")


if __name__ == "__main__":
    main()