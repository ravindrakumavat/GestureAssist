"""Download and validate the MediaPipe Hand Landmarker model."""
from pathlib import Path
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent
MODEL_DIR = PROJECT_DIR / "models"
MODEL_PATH = MODEL_DIR / "hand_landmarker.task"
MODEL_URLS = (
    "https://storage.googleapis.com/mediapipe-assets/hand_landmarker.task",
    "https://github.com/google-ai-edge/mediapipe/releases/download/v0.10.0/hand_landmarker.task",
)
MIN_VALID_SIZE = 100_000  # Reject HTML error pages and incomplete downloads.


def is_valid_model(path: Path) -> bool:
    """Basic integrity check without decoding the binary model as text."""
    try:
        if not path.is_file() or path.stat().st_size < MIN_VALID_SIZE:
            return False
        with path.open("rb") as model_file:
            header = model_file.read(512).lstrip().lower()
        if header.startswith(b"<!doctype html") or header.startswith(b"<html"):
            return False
        if b"<error>" in header or b"<?xml" in header:
            return False
        return True
    except OSError:
        return False


def download_model() -> bool:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    if is_valid_model(MODEL_PATH):
        print(f"Model already exists and passed basic validation: {MODEL_PATH}")
        return True

    if MODEL_PATH.exists():
        print("Existing model is incomplete or invalid; replacing it.")
        MODEL_PATH.unlink(missing_ok=True)

    for url in MODEL_URLS:
        temporary_path = MODEL_PATH.with_suffix(".task.download")
        print(f"Downloading Hand Landmarker model from {url} ...")
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "GestureAssist-model-setup/1.0"}
            )
            with urllib.request.urlopen(request, timeout=45) as response:
                with temporary_path.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)

            if is_valid_model(temporary_path):
                temporary_path.replace(MODEL_PATH)
                print(f"Model downloaded and validated: {MODEL_PATH}")
                return True

            print("Downloaded file failed basic validation.")
            temporary_path.unlink(missing_ok=True)
        except Exception as exc:
            print(f"Download failed: {exc}")
            temporary_path.unlink(missing_ok=True)

    print("Could not download a valid Hand Landmarker model.")
    print("Check your internet connection and try running this script again.")
    return False


if __name__ == "__main__":
    raise SystemExit(0 if download_model() else 1)
