import os
import sys
from PIL import Image
from concurrent.futures import ProcessPoolExecutor, as_completed

def process_image_file(args):
    """
    Converts/compresses an image (TIFF or JPEG) to JPEG with compression, 
    while resizing to max 1440x810 and reducing DPI/quality.
    """
    source_file, dest_file = args
    try:
        with Image.open(source_file) as img:
            # Get DPI (use default if not available)
            dpi = img.info.get('dpi', (200, 200))  # Default DPI if not available
            
            # Resize image to fit within 1440x810 resolution
            max_width, max_height = 1440, 810
            img.thumbnail((max_width, max_height))  # Resize while maintaining aspect ratio
            
            # Convert image to RGB format (for JPEG)
            img = img.convert("RGB")
            
            # Save the image with JPEG compression
            img.save(
                dest_file, 
                "JPEG", 
                quality=50,          # Adjust quality as needed
                dpi=dpi, 
                subsampling="4:2:0", 
                optimize=True
            )
        
        print(f"Compressed: {source_file} -> {dest_file}")
    except Exception as e:
        print(f"Failed to compress {source_file}: {e}")

def get_conversion_tasks(source_dir, dest_dir):
    """
    Generates a list of tasks for image conversion (both TIFF and JPEG).
    All outputs are saved as .jpg.
    """
    tasks = []
    for root, _, files in os.walk(source_dir):
        # Create a corresponding folder structure in the destination directory
        relative_path = os.path.relpath(root, source_dir)
        dest_subfolder = os.path.join(dest_dir, relative_path)
        os.makedirs(dest_subfolder, exist_ok=True)
        
        for file in files:
            lower_file = file.lower()
            if lower_file.endswith((".tif", ".tiff", ".jpg", ".jpeg")):
                source_file = os.path.join(root, file)
                # Regardless of whether it's TIFF or JPEG,
                # we will output a .jpg file
                dest_file = os.path.join(
                    dest_subfolder, 
                    os.path.splitext(file)[0] + ".jpg"
                )
                tasks.append((source_file, dest_file))
    return tasks

def convert_images_fast(source_dir, dest_dir):
    """
    Compresses/resizes TIFF/JPEG files to JPEG in parallel using multiprocessing.
    """
    tasks = get_conversion_tasks(source_dir, dest_dir)
    total_tasks = len(tasks)
    if total_tasks == 0:
        print("No TIFF or JPEG images found to convert.")
        return
    
    print(f"Found {total_tasks} image(s) to compress.")
    
    # Determine the number of workers based on CPU cores
    num_workers = os.cpu_count() or 4  # Default to 4 if os.cpu_count() is None
    
    with ProcessPoolExecutor(max_workers=num_workers) as executor:
        # Submit all tasks to the executor
        future_to_task = {executor.submit(process_image_file, task): task for task in tasks}
        
        # Optionally, you can track progress here
        for future in as_completed(future_to_task):
            pass  # All output is handled within process_image_file
    
    print("Compression completed!")

def main():
    """
    Main function to handle user interaction for image conversion.
    """
    print("=== TIFF/JPEG to JPEG Converter ===")
    print("This program will convert and compress TIFF and JPEG images to optimized JPEGs.")
    print("Enter '0' at any prompt to cancel and exit.\n")
    
    while True:
        try:
            # Prompt for source directory
            source_path = input("Enter the source directory path containing .tif/.tiff/.jpg/.jpeg files (or type '0' to exit): ").strip()
            if source_path == "0":
                print("Exiting the converter. Goodbye!")
                break
            
            if not os.path.isdir(source_path):
                print(f"Error: Source directory '{source_path}' does not exist. Please try again.\n")
                continue
            
            # Prompt for destination directory
            dest_path = input("Enter the destination directory path to save converted .jpg files (or type '0' to exit): ").strip()
            if dest_path == "0":
                print("Exiting the converter. Goodbye!")
                break
            
            # Create destination directory if it doesn't exist
            os.makedirs(dest_path, exist_ok=True)
            
            # Start the conversion process
            convert_images_fast(source_path, dest_path)
            print()  # Add a newline for better readability
            
        except KeyboardInterrupt:
            print("\n\nProgram interrupted by user. Exiting...")
            sys.exit(0)
        except Exception as e:
            print(f"An unexpected error occurred: {e}\n")

if __name__ == "__main__":
    main()
