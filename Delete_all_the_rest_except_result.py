import os
import shutil
import sys

def main(input_dir):
    """
    Clean up folders in 'input_dir'.
    Expects 'input_dir' to be passed in from the OMR program (no user prompts).
    """
    if not os.path.isdir(input_dir):
        print(f"Directory does not exist: {input_dir}")
        return
    
    # List of target folders to delete
    # NOTE: This is called AFTER csv_merge has created the final output CSV
    # So we can safely delete all intermediate folders including Results
    folders_to_delete = ["CheckedOMRs", "Evaluation", "Manual", "Results"]

    # Recursively walk through the input directory from the bottom up
    for root, dirs, files in os.walk(input_dir, topdown=False):
        for folder_name in folders_to_delete:
            folder_path = os.path.join(root, folder_name)
            if os.path.isdir(folder_path):
                try:
                    shutil.rmtree(folder_path)
                    # print(f"Deleted: {folder_path}")
                except Exception as e:
                    print(f"Error deleting {folder_path}: {e}")

    # After deleting specific folders, also remove any remaining empty directories
    # This cleans up the mirrored input folder structure that was created during processing
    # Walk is already bottom-up (topdown=False), so we can safely remove empty dirs
    for root, dirs, files in os.walk(input_dir, topdown=False):
        # Skip the root directory itself
        if root == input_dir:
            continue

        # If this directory is empty (no files and no subdirectories after cleanup)
        try:
            if not os.listdir(root):  # Empty directory
                os.rmdir(root)
                # print(f"Removed empty directory: {root}")
        except Exception as e:
            # Ignore errors (e.g., permission issues, directory not empty)
            pass

    # print("Finished removing the specified folders.")

if __name__ == "__main__":
    """
    If you do 'python cleanup_after_omr.py /path/to/input_dir', it will run.
    Otherwise, if no argument is provided, it will print usage info.
    """
    if len(sys.argv) > 1:
        input_path = sys.argv[1]
        main(input_path)
    else:
        print("Usage: python cleanup_after_omr.py <path-to-input-dir>")
