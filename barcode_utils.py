import os
import sys
from pathlib import Path

import cv2


def _configure_macos_zbar() -> None:
    """Teach pyzbar where zbar lives on macOS.

    ``ctypes.util.find_library`` does not search Apple Silicon Homebrew paths,
    and a frozen CRATOR app keeps its private copy under ``sys._MEIPASS``.
    Patching pyzbar's lookup function before importing its wrapper keeps the
    Windows loader untouched while making both macOS layouts deterministic.
    """

    if sys.platform != "darwin":
        return

    import ctypes.util
    import pyzbar.zbar_library

    candidates = []
    configured = os.environ.get("CRATOR_ZBAR_LIBRARY", "").strip()
    if configured:
        candidates.append(Path(configured).expanduser())

    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidates.extend(
        [
            bundle_root / "native" / "libzbar.dylib",
            bundle_root / "native" / "libzbar.0.dylib",
            Path("/opt/homebrew/opt/zbar/lib/libzbar.dylib"),
            Path("/usr/local/opt/zbar/lib/libzbar.dylib"),
            Path("/opt/local/lib/libzbar.dylib"),
        ]
    )

    zbar_path = next((path.resolve() for path in candidates if path.is_file()), None)
    if zbar_path is None:
        return

    original_find_library = ctypes.util.find_library
    pyzbar.zbar_library.find_library = (
        lambda name: str(zbar_path)
        if name == "zbar"
        else original_find_library(name)
    )


_configure_macos_zbar()

from pyzbar.pyzbar import decode

def read_barcode_data_from_file(image_array, image_path, max_dim=1280, barcode_lock=None):
    """
    Read and decode barcodes from an image array (already loaded).
    Optionally resize large images to accelerate decoding.

    Parameters:
    - image_array: Grayscale image array (numpy array from cv2.imread).
    - image_path: Path to the image file (for metadata only).
    - max_dim (optional): Maximum width/height for resizing to speed up decoding.
    - barcode_lock (optional): Threading lock for thread-safe barcode decoding.

    Returns:
    - A dictionary containing decoded barcode data and metadata.
    """
    # Normalize path to use native OS separators (backslashes on Windows)
    normalized_path = os.path.normpath(image_path)
    data = {
        'Subject S Code': None,
        'Paper Type': None,
        'Class S No': None,
        'File Name': normalized_path,
        'Folder': os.path.basename(os.path.dirname(normalized_path)),
    }

    # 1. Use provided image array instead of reading from file
    img_gray = image_array
    if img_gray is None:
        return data  # Return defaults if the image couldn't be read

    # 2. Optionally resize if dimensions exceed max_dim
    height, width = img_gray.shape
    if max(height, width) > max_dim:
        scale_factor = max_dim / float(max(height, width))
        new_width = int(width * scale_factor)
        new_height = int(height * scale_factor)
        img_gray = cv2.resize(
            img_gray, (new_width, new_height), interpolation=cv2.INTER_AREA
        )

    # 3. Decode barcodes with thread-safe lock if provided
    # CRITICAL: Make a COPY of the image data to prevent memory sharing issues
    # between threads. Pyzbar's C library may have issues with shared memory buffers.
    img_copy = img_gray.copy()

    if barcode_lock:
        with barcode_lock:
            barcodes = decode(img_copy)
    else:
        barcodes = decode(img_copy)

    for barcode in barcodes:
        barcode_value = barcode.data.decode('utf-8').strip()
        if not barcode_value:
            continue

        # Distinguish different barcodes based on content
        if barcode_value[0].isalpha():
            data['Subject S Code'] = barcode_value
        elif barcode_value in ['00BB', '00AA', '00CC', '00DD']:
            data['Paper Type'] = barcode_value
        else:
            data['Class S No'] = barcode_value

    return data


def process_directory(directory_path):
    """
    Process all image files in a directory to decode barcodes.

    Parameters:
    - directory_path: Path to the directory containing image files.

    Returns:
    - A list of dictionaries containing decoded barcode data for each image.
    """
    results = []
    supported_extensions = ('.png', '.jpg', '.jpeg', '.tiff', '.bmp')

    # Collect image files in the directory
    image_files = [
        os.path.join(directory_path, f)
        for f in os.listdir(directory_path)
        if f.lower().endswith(supported_extensions)
    ]

    # Process each image file (single-threaded)
    for image_path in image_files:
        # Read image and pass to barcode function
        img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        result = read_barcode_data_from_file(img, image_path)
        results.append(result)

    return results

# Example usage (uncomment to run as a script):
# if __name__ == "__main__":
#     directory = "inputs"  # Replace with your own path
#     barcode_results = process_directory(directory)
#     for item in barcode_results:
#         print(item)
