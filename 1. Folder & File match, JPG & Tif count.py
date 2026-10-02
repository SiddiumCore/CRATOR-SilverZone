import os
import sys

def validate_prefixes(directory):
    """
    Validates that all files in each subfolder start with the first 7 characters of the subfolder's name.
    Returns a tuple containing a boolean indicating overall correctness and a list of mismatch details.
    """
    all_folders_ok = True
    mismatches = []

    # List all subfolders
    try:
        subfolders = [
            d for d in os.listdir(directory) 
            if os.path.isdir(os.path.join(directory, d))
        ]
    except PermissionError:
        print(f"Permission denied: Cannot access directory '{directory}'.")
        return False, []

    # Iterate over each subfolder
    for subfolder in subfolders:
        prefix = subfolder[:7]
        subfolder_path = os.path.join(directory, subfolder)

        # List all files in the subfolder
        try:
            files_in_subfolder = [
                f for f in os.listdir(subfolder_path)
                if os.path.isfile(os.path.join(subfolder_path, f))
            ]
        except PermissionError:
            print(f"Permission denied: Cannot access files in '{subfolder_path}'. Skipping this folder.")
            continue

        mismatch_count = 0

        # Check each file's prefix
        for filename in files_in_subfolder:
            if not filename.startswith(prefix):
                mismatch_count += 1

        if mismatch_count > 0:
            all_folders_ok = False
            mismatches.append((subfolder, mismatch_count, prefix))

    return all_folders_ok, mismatches

def check_nested_folders(directory):
    """
    Checks if there are any folders inside the subfolders.
    Returns a list of tuples containing the subfolder name and the list of nested folder names found.
    """
    nested_results = []
    
    # Iterate through items in the main directory
    try:
        items = os.listdir(directory)
    except PermissionError:
        return []

    for item in items:
        subfolder_path = os.path.join(directory, item)
        
        # We only care about directories (subfolders)
        if os.path.isdir(subfolder_path):
            found_folders = []
            try:
                # Look inside the subfolder
                for inner_item in os.listdir(subfolder_path):
                    inner_item_path = os.path.join(subfolder_path, inner_item)
                    # Check if the inner item is a directory
                    if os.path.isdir(inner_item_path):
                        found_folders.append(inner_item)
            except PermissionError:
                print(f"Permission denied: Cannot access '{subfolder_path}'. Skipping nested folder check for this folder.")
                continue
            
            # If we found folders inside, record them
            if found_folders:
                nested_results.append((item, found_folders))
                
    return nested_results

def count_image_files(directory):
    """
    Counts .tif/.tiff and .jpg/.jpeg files in each subfolder.
    Returns a tuple containing a list of folders with .tif files and total counts.
    """
    total_tif = 0
    total_jpg = 0
    folders_with_tif = []

    # Iterate through each subfolder
    try:
        items = os.listdir(directory)
    except PermissionError:
        return [], 0, 0

    for item in items:
        subfolder_path = os.path.join(directory, item)
        
        if os.path.isdir(subfolder_path):
            tif_count = 0
            jpg_count = 0

            try:
                # Iterate through files in the subfolder
                for file in os.listdir(subfolder_path):
                    file_lower = file.lower()
                    if file_lower.endswith('.tif') or file_lower.endswith('.tiff'):
                        tif_count += 1
                    elif file_lower.endswith('.jpg') or file_lower.endswith('.jpeg'):
                        jpg_count += 1
            except PermissionError:
                print(f"Permission denied: Cannot access files in '{subfolder_path}'. Skipping file counting for this folder.")
                continue

            # Update total counts
            total_tif += tif_count
            total_jpg += jpg_count

            # If the subfolder has .tif files, add to the list
            if tif_count > 0:
                folders_with_tif.append((item, tif_count, jpg_count))

    return folders_with_tif, total_tif, total_jpg

def process_directory(directory):
    """
    Processes a single directory by performing prefix validation, nested folder checking, and image file counting.
    """
    print(f"\nProcessing Directory: {directory}")
    print("="*50)
    
    # 1. Validate prefixes
    print("\n--- Prefix Validation ---")
    all_folders_ok, mismatches = validate_prefixes(directory)

    if all_folders_ok:
        print("All subfolders contain matching file names!")
    else:
        for folder, count, prefix in mismatches:
            print(f"Folder '{folder}': {count} file(s) do NOT match the expected prefix '{prefix}'.")

    # 2. Check for nested folders (NEW FEATURE)
    print("\n--- Nested Folder Check ---")
    nested_folders = check_nested_folders(directory)
    
    if nested_folders:
        print("WARNING: Found folders inside the following subfolders (where only images were expected):")
        for parent_folder, inner_folders in nested_folders:
            print(f" - Inside '{parent_folder}': Found nested folder(s) {inner_folders}")
    else:
        print("No unexpected nested folders found.")

    # 3. Count image files
    print("\n--- Image File Counting ---")
    folders_with_tif, total_tif, total_jpg = count_image_files(directory)

    if folders_with_tif:
        print("Folders containing .tif/.tiff files:")
        for folder, tif, jpg in folders_with_tif:
            print(f" - {folder}: {tif} .tif/.tiff files, {jpg} .jpg/.jpeg files")
    else:
        print("No folders contain .tif/.tiff files.")

    # Display total counts
    print("\nTotal counts across all subfolders:")
    print(f" - .tif/.tiff files: {total_tif}")
    print(f" - .jpg/.jpeg files: {total_jpg}")
    print("="*50)

def main():
    """
    Main function to handle user interaction and directory processing loop.
    """
    print("=== Directory Processor ===")
    print("This program performs the following tasks on each specified directory:")
    print("1. Validates that all files in each subfolder start with the first 7 characters of the subfolder's name.")
    print("2. Checks if there are any unexpected folders inside the subfolders.")
    print("3. Counts .tif/.tiff and .jpg/.jpeg files within each subfolder.")
    print("Type 'exit' at any prompt to terminate the program.\n")

    while True:
        try:
            # Prompt the user for the directory path
            directory = input("Enter the directory path (or type 'exit' to quit): ").strip()

            # Allow the user to exit by typing 'exit'
            if directory.lower() == 'exit':
                print("\nThank you for using the Directory Processor. Goodbye!")
                break

            # Verify the input is a valid directory
            if not os.path.isdir(directory):
                print(f"Error: '{directory}' is not a valid directory. Please try again.")
                continue

            # Get all subfolders
            subfolders = [
                d for d in os.listdir(directory) 
                if os.path.isdir(os.path.join(directory, d))
            ]

            if not subfolders:
                print("No subfolders found in the specified directory.")
            else:
                # Process the directory
                process_directory(directory)

        except KeyboardInterrupt:
            print("\n\nProgram interrupted by user. Exiting...")
            sys.exit(0)
        except EOFError:
            print("\n\nEnd of input detected. Exiting...")
            sys.exit(0)

if __name__ == "__main__":
    main()