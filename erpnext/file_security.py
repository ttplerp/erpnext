import os
import frappe

BLOCKED_EXTENSIONS = {
    ".php", ".php3", ".php4", ".php5",
    ".phtml", ".phar",
    ".jsp", ".jspx",
    ".asp", ".aspx",
    ".cgi", ".pl",
    ".html", ".htm",
    ".js", ".sh", ".py",
    ".exe", ".bat", ".cmd",
    ".com", ".dll", ".so"
}

def validate_uploaded_file(doc, method=None):
    filename = doc.file_name or ""

    # Check every suffix to catch double extensions
    extensions = {
        "." + part.lower()
        for part in filename.split(".")[1:]
    }

    if extensions.intersection(BLOCKED_EXTENSIONS):
        frappe.throw(
            "This file type is not permitted for security reasons."
        )
