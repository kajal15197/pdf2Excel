from flask import Flask, request, jsonify, make_response
from flask_cors import CORS
import camelot
import io
import re
import pandas as pd
import os 

app = Flask(__name__)
CORS(app)

read_table={}
# Helper Functions for Time Conversion and Normalization (Unchanged)

def time_to_minutes(time_str):
    """'HH:MM' time string ko midnight se minutes mein convert karta hai."""
    if time_str == '24:00':
        return 24 * 60
    parts = time_str.split(':')
    if len(parts) != 2: return -1
    try:
        h, m = map(int, parts)
        if h < 0 or h > 24 or m < 0 or m >= 60: return -1 
        return h * 60 + m
    except ValueError:
        return -1

def minutes_to_time(minutes):
    """Midnight se minutes ko 'HH:MM' time string mein convert karta hai."""
    if minutes == 24 * 60:
        return '24:00'
    h = minutes // 60
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def extract_accepted_scheduling_data(file_stream):
    """
    Given a file stream, it extracts time blocks and capacity using Camelot.
    Returns: List of dictionaries OR None if extraction fails.
    """
    extracted_data = []
    time_regex = re.compile(r'^\s*\d{1,2}:\d{2}\s*$', re.IGNORECASE)

    try:
        # Load PDF from stream.
        tables = camelot.read_pdf(file_stream, pages="all", flavor="stream") 
    except Exception as e:
        # Log the error but return None to signal failure
        print(f"Error during PDF extraction: {e}")
        return None

    for table in tables:
        df = table.df
        read_table=df
        print('tables',read_table)
        for index in range(len(df)):
            row = df.iloc[index]
            cleaned_row = [re.sub(r'[^\x00-\x7F]+', '', str(x)).strip().replace('\n', ' ') for x in row.tolist()]
            
            if any("Capacity Approved" in cell or "Total MWh" in cell or "Remarks" in cell for cell in cleaned_row):
                continue

            if len(cleaned_row) < 3: 
                continue
                
            for i in range(len(cleaned_row) - 2):
                from_candidate = cleaned_row[i]
                to_candidate = cleaned_row[i+1]
                
                is_valid_time_from = bool(time_regex.match(from_candidate))
                is_valid_time_to = bool(time_regex.match(to_candidate) or to_candidate.strip() == '24:00')

                if is_valid_time_from and is_valid_time_to:
                    capacity_mw = None
                    
                    for j in range(i + 2, len(cleaned_row)):
                        cell_value = cleaned_row[j].replace(',', '').strip()
                        try:
                            capacity_value = float(cell_value)
                            if capacity_value >= 0:
                                capacity_mw = capacity_value 
                                break
                        except ValueError:
                            continue 
                    
                    if capacity_mw is not None:
                        extracted_data.append({
                            "Block Range (From–To)": f"{from_candidate}–{to_candidate}",
                            "Capacity Approved (MW)": capacity_mw
                        })
                        break
                        
    return extracted_data

def normalize_to_96_blocks(extracted_data):
    """
    Extracted data ko 00:00 se 24:00 tak 96 (15-minute) blocks mein normalize karta hai.
    Returns a dictionary: {start_min: capacity_value}
    """
    normalized_capacity = {}
    
    # 1. 96 blocks ko 0.0 capacity se initialize karein
    for i in range(96):
        start_min = i * 15
        normalized_capacity[start_min] = 0.0
    
    # 2. Extracted data ko 96 blocks par map karein
    for item in extracted_data:
        capacity = item["Capacity Approved (MW)"] 
        
        try:
            capacity = float(capacity)
        except (ValueError, TypeError):
            continue 
            
        block_range_str = item["Block Range (From–To)"].replace('–', '-').replace('—', '-')
        
        try:
            from_time_str, to_time_str = block_range_str.split('-')
        except ValueError:
             continue

        start_min = time_to_minutes(from_time_str.strip())
        end_min = time_to_minutes(to_time_str.strip())
        
        if start_min == -1 or end_min == -1 or start_min >= end_min:
             continue

        current_min = start_min
        while current_min < end_min:
            if current_min in normalized_capacity:
                normalized_capacity[current_min] = capacity
            current_min += 15
            
    return normalized_capacity

def normalize_and_merge_data(all_file_data):
    """
    Saare normalized data ko ek master list of dictionaries mein merge karta hai.
    all_file_data is: {file_key: {start_min: capacity_value, ...}, ...}
    
    Output structure (list): 
    [
        {"Time Block": "00:00 - 00:15", "Solar (MW)": 0.0, "Okpcl (MW)": 50.0, ...},
        ...
    ]
    """
    # 96-block key order create karein (0, 15, 30, ..., 1425)
    all_start_mins = [i * 15 for i in range(96)]
    
    final_output = []
    
    for start_min in all_start_mins:
        block_range = f"{minutes_to_time(start_min)} - {minutes_to_time(start_min + 15)}"
        
        block_entry = {"Time Block": block_range}
        
        # Har file ke data ko is block entry mein daalein
        for file_key, normalized_capacity in all_file_data.items():
            # Agar capacity nahi mili toh default 0.0
            block_entry[f"{file_key} (MW)"] = normalized_capacity.get(start_min, 0.0)
            
        final_output.append(block_entry)
        
    return final_output

def convert_to_excel(data):
    """List of dictionaries ko Excel (XLSX) format mein convert karta hai."""
    if not data:
        return io.BytesIO().getvalue() 

    df = pd.DataFrame(data)
    
    # Ensure 'Time Block' is the first column
    cols = ['Time Block'] + [col for col in df.columns if col != 'Time Block']
    df = df[cols]
    
    excel_stream = io.BytesIO()
    
    # index=False ensures the DataFrame index (0, 1, 2...) is not written to the Excel file.
    df.to_excel(excel_stream, index=False, sheet_name='96 Block Schedule', engine='openpyxl') 
    
    excel_stream.seek(0)
    return excel_stream.read()


# Flask Route (Unchanged)


@app.route("/upload", methods=["POST"])
def upload_file():
    # Multiple files ko 'pdfs[]' key se receive karein
    files = request.files.getlist('pdfs[]')
    
    if not files:
        return jsonify({"error": "No files found with key 'pdfs[]' in the request."}), 400

    all_file_data = {}
    
    for f in files:
        # File extension hata kar key banayein (e.g., 'solar.pdf' -> 'Solar')
        file_base_name = os.path.splitext(f.filename)[0]
        # First letter capital kar dein for better column names
        file_key = file_base_name.capitalize() 

        # File ko stream mein padhein
        file_stream = io.BytesIO(f.read())
        
        # 1. Raw data extraction
        raw_data = extract_accepted_scheduling_data(file_stream)   
        if raw_data is None:
            # Extraction error occurred (e.g., Camelot failure)
            return jsonify({"error": f"Failed to process PDF: {f.filename}. Camelot encountered an issue."}), 500

        if not raw_data:
            # Data nahi mila but extraction was successful
            print(f"Warning: Could not find scheduling data in {f.filename}. Skipping this file.")
            continue

        # 2. Data normalization (96 blocks)
        normalized_data = normalize_to_96_blocks(raw_data)
        
        # 3. Master dictionary mein store karein
        all_file_data[file_key] = normalized_data

    if not all_file_data:
        # Agar koi bhi PDF successfully process nahi hua
        return jsonify({"message": "Successfully received PDFs but could not extract valid scheduling data from any of them. Check PDF formats."}), 200

    # 4. Data merge (All files into one structure)
    final_merged_data = normalize_and_merge_data(all_file_data)

    # 5. Convert to Excel format (bytes)
    excel_output_bytes = convert_to_excel(final_merged_data)
    
    # 6. Create Flask response for file download
    response = make_response(excel_output_bytes)
    response.headers["Content-Disposition"] = "attachment; filename=merged_schedule_96_blocks.xlsx"
    response.headers["Content-type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    
    return response
@app.route("/upload/results")
def results():
    return  read_table # <--- ADDED RETURN
if __name__ == "__main__":
    app.run(debug=True, port=5000, use_reloader=False)