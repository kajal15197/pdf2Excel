import { useState } from 'react';
import axios from "axios";
import { Upload, FileText, Download, XCircle, Loader2 } from 'lucide-react';

// Helper function to handle file download (Unchanged)
const downloadFile = (data: Blob, fileName: string, mimeType: string) => {
    const blob = new Blob([data], { type: mimeType });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName; 
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
};

// Assuming the Flask server runs on 127.0.0.1:5000
const API_URL = 'http://127.0.0.1:5000/upload';

function App() {
    // State to store multiple files
    const [fileList, setFileList] = useState<File[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [message, setMessage] = useState('');
    const [isError, setIsError] = useState(false);

    // Use proper type for event in TypeScript
    const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files.length > 0) {
            // Convert FileList to a File array
            const files = Array.from(e.target.files);
            setFileList(files);
            console.log("fileList",fileList);
            setIsError(false);
        } else {
            setFileList([]);
        }
        setMessage('');
    };

    const handleUpload = async () => {
        if (fileList.length === 0) {
            setMessage("Please select at least one PDF file first.");
            setIsError(true);
            return;
        }

        setIsLoading(true);
        setMessage(`Processing ${fileList.length} files and merging schedules...`);
        setIsError(false);

        const formData = new FormData();
        // Crucial change: Append each file to the formData using the key 'pdfs[]'
        fileList.forEach(file => {
            formData.append("pdfs[]", file);
        });

        const EXCEL_MIME_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

        try {
            const res = await axios.post(API_URL, formData, {
                headers: {
                    "Content-Type": "multipart/form-data",
                },
                responseType: 'blob', // Expect the response as a Blob
            });

            // --- Handle Success or Server Message ---
            
            const disposition = res.headers['content-disposition'];
            const defaultFilename = 'merged_schedule_96_blocks.xlsx'; 
            let extractedFilename = defaultFilename;

            if (disposition && disposition.indexOf('filename=') !== -1) {
                // Extract filename robustly
                extractedFilename = disposition.split('filename=')[1].replace(/"/g, '').trim();
            }

            // Check if the response is a downloadable file (Excel MIME type)
            if (res.data.type === EXCEL_MIME_TYPE || (res.data.type === 'application/octet-stream' && extractedFilename.endsWith('.xlsx'))) {
                downloadFile(res.data, extractedFilename, EXCEL_MIME_TYPE);
                setMessage(`Success! ${fileList.length} files merged. The 96-block schedule has been downloaded as "${extractedFilename}".`);
                setIsError(false);
            } else {
                // Response is likely a JSON message (error or status code 200 without file)
                const reader = new FileReader();
                reader.onload = function(event) {
                    const result = event.target?.result as string;
                    if (!result) {
                        setMessage("Error: Could not read server response.");
                        setIsError(true);
                        return;
                    }
                    try {
                        const jsonResponse = JSON.parse(result);
                        
                        // Check if it's a specific message or general error
                        const responseMsg = jsonResponse.message || jsonResponse.error || 'Upload successful, but received unexpected data format.';
                        setMessage(responseMsg);
                        setIsError(jsonResponse.error ? true : false); // Error if 'error' key exists
                        
                    } catch (e) {
                        setMessage('Upload successful, but received unexpected data format or an unreadable error.');
                        setIsError(true);
                    }
                };
                reader.readAsText(res.data as Blob);
            }

        } catch (err) {
            console.error("Error in getting response:", err);
            let errorMessage = `Failed to connect to server or process file. Ensure your Flask server is running on ${API_URL}.`;
            
            if (axios.isAxiosError(err) && err.response && err.response.data) {
                const errorBlob = err.response.data as Blob;
                const reader = new FileReader();
                reader.onload = function(event) {
                    const result = event.target?.result as string;
                    try {
                        const jsonError = JSON.parse(result);
                        setMessage(`Server Error: ${jsonError.error || "Unknown server error."}`);
                    } catch (e) {
                        setMessage(errorMessage); 
                    }
                };
                reader.readAsText(errorBlob);
            } else {
                setMessage(errorMessage);
            }
            setIsError(true);
        } finally {
            setIsLoading(false);
        }
    };

    const getMessageClass = () => {
        if (!message) return 'text-gray-500';
        if (isError) return 'text-red-400';
        if (message.startsWith('Success')) return 'text-green-400';
        return 'text-cyan-300';
    };

    const displayFileName = fileList.length > 0 
        ? `${fileList.length} File(s) Selected`
        : "Upload PDF(s)";

    return (
        <div className="  min-h-screen p-6 sm:p-10 font-sans flex items-start justify-center">
            <style>{`
                @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');
                .font-sans { font-family: 'Inter', sans-serif; }
            `}</style>
            <div className="flex flex-col items-center justify-center w-full max-w-lg mt-20">
                <div className="flex flex-col items-center p-8 sm:p-10 w-full    bg-black border-4   border-gray-700 rounded-3xl shadow-2xl shadow-neutral-500 transition duration-500 ease-in-out">
                    <h1 className="text-center text-3xl sm:text-4xl font-extrabold text-white mb-6 tracking-wider">
                        <FileText className="inline-block w-8 h-8 sm:w-10 sm:h-10 text-cyan-400 mr-2" />
                        Multi-PDF Schedule Merger
                    </h1>
                    <p className="text-gray-400 mb-8 text-center text-sm max-w-xs">
                        Upload **multiple** Scheduling Accepted PDFs to merge them into a single **96-block** Excel (.xlsx) schedule.
                    </p>
                    
                    <div className="flex flex-col sm:flex-row items-center gap-4 w-full justify-center">
                        <input
                            type="file"
                            id="pdfInput"
                            accept="application/pdf"
                            onChange={handleFileChange}
                            className="hidden"
                            disabled={isLoading}
                            multiple // Allow multiple file selection
                        />

                        <label
                            htmlFor="pdfInput"
                            className={`flex items-center justify-center cursor-pointer px-5 py-3 rounded-xl shadow-md font-semibold text-sm transition w-full sm:w-auto ${
                                isLoading 
                                    ? 'bg-gray-600 text-gray-300 cursor-not-allowed' 
                                    : 'bg-gray-200 text-gray-900 hover:bg-gray-300 transform hover:scale-[1.02]'
                            }`}
                        >
                            <Upload className="w-5 h-5 mr-2" />
                            {displayFileName}
                        </label>

                        <button
                            className={`flex items-center justify-center px-5 py-3 rounded-xl shadow-lg font-bold text-sm transition duration-300 ease-in-out w-full sm:w-auto ${
                                isLoading || fileList.length === 0
                                    ? 'bg-gray-600 text-gray-400 cursor-not-allowed'
                                    : 'bg-cyan-600 text-white hover:bg-cyan-500 transform hover:scale-105 shadow-cyan-500/50'
                            }`}
                            onClick={isLoading || fileList.length === 0 ? () => {} : handleUpload}
                            disabled={isLoading || fileList.length === 0}
                        >
                            {isLoading ? (
                                <Loader2 className="animate-spin w-5 h-5 mr-2" />
                            ) : (
                                <Download className="w-5 h-5 mr-2" />
                            )}
                            {isLoading ? 'Processing...' : 'Merge & Download'}
                        </button>
                    </div>

                    {/* Message Box for Status/Error */}
                    <div className={`mt-8 p-4 rounded-lg w-full text-center ${message ? 'bg-gray-700/50 border border-current' : 'border border-transparent'}`}>
                        <p className={`font-medium text-sm ${getMessageClass()}`}>
                            {isError && message ? <XCircle className="inline w-4 h-4 mr-1 mb-0.5" /> : ''}
                            {message || 'Awaiting file selection...'}
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default App;