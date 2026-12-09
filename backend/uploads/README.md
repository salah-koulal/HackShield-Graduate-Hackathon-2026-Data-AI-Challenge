# Uploads Folder

The `uploads/` folder stores claim files uploaded to the backend, such as PDFs and images.

## What It Does

- Acts as temporary or persistent local file storage.
- Keeps uploaded document content separate from database metadata.
- Allows parsing and vision modules to read uploaded documents.

Database records should contain document metadata and file references. Upload contents should not be committed to Git. The local `.gitignore` prevents user files and generated uploads from being added accidentally.
