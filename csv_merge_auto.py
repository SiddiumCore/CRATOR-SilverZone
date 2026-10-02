import os
import pandas as pd

from src.tools.access_export import export_csv_to_access

def merge_csvs_automatically(
    input_dir,
    output_dir,
    results_folder_name="Results",
    export_access=True,
):
    """
    Merges CSV files found inside Results folders under 'input_dir'
    and writes the merged result into 'output_dir/<input_dir_name>.csv'.
    No GUI is used. Print statements show progress/status.
    """
    input_dir = os.path.abspath(input_dir)
    output_dir = os.path.abspath(output_dir)

    # Collect only generated result CSV files. This avoids mixing Manual/Error,
    # Evaluation, or stale final CSV files into the user's final output.
    csv_files = []
    for root, dirs, files in os.walk(input_dir):
        if os.path.basename(root) != results_folder_name:
            continue
        for file in files:
            if file.lower().endswith('.csv'):
                csv_files.append(os.path.join(root, file))

    if not csv_files:
        error_msg = f"CRITICAL ERROR: No result CSV files found under: {input_dir}"
        print(error_msg)
        raise FileNotFoundError(error_msg)  # Raise exception instead of silent return

    # Sort for deterministic order
    csv_files.sort()

    combined_df = pd.DataFrame()

    # Read and combine
    failed_files = []
    for file in csv_files:
        try:
            # Preserve every cell exactly as text. CRATOR IDs can look numeric
            # while still needing leading zeroes or letters preserved.
            df = pd.read_csv(
                file,
                engine='python',
                escapechar=None,
                dtype=str,
                keep_default_na=False,
            )
            combined_df = pd.concat([combined_df, df], ignore_index=True)
        except Exception as e:
            failed_files.append((file, str(e)))

    if failed_files:
        details = "; ".join(f"{path}: {err}" for path, err in failed_files)
        raise RuntimeError(f"Failed to read {len(failed_files)} result CSV file(s): {details}")

    # Check if merged DataFrame is empty (all files were empty or unreadable)
    if combined_df.empty:
        error_msg = f"CRITICAL ERROR: All CSV files under {input_dir} are empty or unreadable"
        print(error_msg)
        raise ValueError(error_msg)

    # Extract the input directory's base name
    input_dir_name = os.path.basename(os.path.normpath(input_dir))

    # Construct the output file name based on the input directory name
    output_file_name = f"{input_dir_name}.csv"
    output_path = os.path.join(output_dir, output_file_name)
    temp_output_path = f"{output_path}.tmp"
    
    try:
        os.makedirs(output_dir, exist_ok=True)
        print("CRATOR_STAGE status=merging_csv message=Merging result CSV files")
        # Write atomically so a failed export never leaves a half-written final CSV.
        combined_df.to_csv(temp_output_path, index=False)
        os.replace(temp_output_path, output_path)
        print(f"Merge completed! Merged CSV saved as: {output_path}")
        try:
            if not export_access:
                print("CRATOR_STAGE status=access_skipped message=Access export deferred")
                return output_path
            print("CRATOR_STAGE status=creating_access message=Creating Microsoft Access database")
            access_result = export_csv_to_access(output_path)
            if access_result.ok:
                print("CRATOR_STAGE status=access_done message=Access database ready")
                print(
                    "Access export completed! "
                    f"Database saved as: {access_result.accdb_path} "
                    f"(table FRMDATA, {access_result.rows_exported} rows)"
                )
            else:
                print("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
                details = (
                    f" Details written to: {access_result.warning_path}"
                    if access_result.warning_path
                    else ""
                )
                print(f"Access export skipped. {access_result.message}{details}")
        except Exception as access_error:
            print("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
            print(
                "Access export skipped. "
                "Install Microsoft Access or Microsoft Access Database Engine, then run CRATOR again. "
                f"Details: {access_error}"
            )
        return output_path
    except Exception as e:
        if os.path.exists(temp_output_path):
            try:
                os.remove(temp_output_path)
            except OSError:
                pass
        raise RuntimeError(f"Failed to write the merged CSV at {output_path}: {e}") from e

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Merge OMR Results CSV files from a directory into a single CSV.")
    parser.add_argument("input_dir", help="Path to the input directory containing CSV files.")
    parser.add_argument("output_dir", help="Path to the directory where the merged CSV will be saved.")

    args = parser.parse_args()

    # Ensure output directory exists
    if not os.path.exists(args.output_dir):
        os.makedirs(args.output_dir)

    merge_csvs_automatically(args.input_dir, args.output_dir)
