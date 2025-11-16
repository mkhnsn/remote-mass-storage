#!/usr/bin/env python3
import os
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler
from html import escape

HOST = "0.0.0.0"
PORT = 8080

SYNC_DIR = "/home/pi/file_sync"
UPDATE_SCRIPT = "/usr/local/bin/update_usb_image.sh"

HTML_PAGE = """\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Remote USB File Upload</title>
  <style>
    body {{
      font-family: system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
      max-width: 40rem;
      margin: 2rem auto;
      padding: 1.5rem;
      background: #111827;
      color: #e5e7eb;
    }}
    h1 {{
      font-size: 1.5rem;
      margin-bottom: 0.5rem;
    }}
    form {{
      margin-top: 1rem;
      padding: 1rem;
      border-radius: 0.5rem;
      border: 1px solid #374151;
      background: #020617;
    }}
    input[type="file"] {{
      margin: 0.5rem 0;
    }}
    button {{
      margin-top: 0.5rem;
      padding: 0.4rem 0.9rem;
      border-radius: 0.375rem;
      border: 1px solid #4b5563;
      background: #0ea5e9;
      color: #020617;
      font-weight: 600;
      cursor: pointer;
    }}
    button:hover {{
      background: #38bdf8;
    }}
    .msg {{
      margin-top: 1rem;
      padding: 0.75rem;
      border-radius: 0.5rem;
      border: 1px solid #374151;
      background: #020617;
      font-size: 0.9rem;
      white-space: pre-line;
    }}
    .files {{
      margin-top: 1rem;
      font-size: 0.85rem;
      color: #9ca3af;
    }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
      font-size: 0.85rem;
      background: #020617;
      padding: 0.1rem 0.25rem;
      border-radius: 0.25rem;
    }}
  </style>
</head>
<body>
  <h1>Remote USB File Upload</h1>
  <p>
    Upload files into the sync directory <code>{sync_dir}</code>.<br/>
    After upload, the backing image for the virtual USB drive is refreshed automatically.
  </p>

  <form method="POST" enctype="multipart/form-data">
    <label for="file">Select one or more files:</label><br/>
    <input id="file" name="files" type="file" multiple required />
    <br/>
    <button type="submit">Upload &amp; Refresh USB</button>
  </form>

  {message_block}

  <div class="files">
    <strong>Current files in sync directory:</strong><br/>
    {file_list}
  </div>
</body>
</html>
"""


def parse_multipart(body: bytes, boundary: bytes):
    """
    Super-simple multipart/form-data parser.
    Returns list of dicts with keys: name, filename, data.
    """
    parts = []
    if not boundary:
        return parts

    delimiter = b"--" + boundary
    sections = body.split(delimiter)

    for section in sections:
        section = section.strip(b"\r\n")
        if not section or section == b"--":
            continue

        try:
            headers_raw, data = section.split(b"\r\n\r\n", 1)
        except ValueError:
            continue

        headers_lines = headers_raw.split(b"\r\n")
        disp = None
        for line in headers_lines:
            if line.lower().startswith(b"content-disposition:"):
                disp = line.decode("utf-8", "ignore")
                break
        if not disp:
            continue

        name = None
        filename = None
        for part in disp.split(";"):
            part = part.strip()
            if part.startswith("name="):
                name = part.split("=", 1)[1].strip('"')
            elif part.startswith("filename="):
                filename = part.split("=", 1)[1].strip('"')

        # Trim final CRLF if present
        if data.endswith(b"\r\n"):
            data = data[:-2]

        parts.append({
            "name": name,
            "filename": filename,
            "data": data,
        })

    return parts


class FileUploadHandler(BaseHTTPRequestHandler):
    def _render_page(self, message: str = ""):
        try:
            files = sorted(os.listdir(SYNC_DIR))
        except FileNotFoundError:
            files = []

        if not files:
            file_list = "(no files yet)"
        else:
            file_list = "<br/>".join(escape(f) for f in files)

        if message:
            message_block = f'<div class="msg">{escape(message)}</div>'
        else:
            message_block = ""

        html = HTML_PAGE.format(
            sync_dir=SYNC_DIR,
            message_block=message_block,
            file_list=file_list,
        )
        return html.encode("utf-8")

    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404, "Not found")
            return

        body = self._render_page()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self.send_error(400, "Expected multipart/form-data")
            return

        # Extract boundary
        boundary = None
        for part in content_type.split(";"):
            part = part.strip()
            if part.startswith("boundary="):
                boundary = part.split("=", 1)[1]
                break

        if not boundary:
            self.send_error(400, "Missing multipart boundary")
            return

        boundary_bytes = boundary.encode("utf-8")
        length = int(self.headers.get("Content-Length", "0") or "0")
        body_bytes = self.rfile.read(length)

        os.makedirs(SYNC_DIR, exist_ok=True)

        saved_files = []
        for part in parse_multipart(body_bytes, boundary_bytes):
            filename = part.get("filename")
            data = part.get("data", b"")
            if not filename:
                continue
            safe_name = os.path.basename(filename)
            dest_path = os.path.join(SYNC_DIR, safe_name)
            with open(dest_path, "wb") as f:
                f.write(data)
            saved_files.append(safe_name)

        msg_lines = []
        if saved_files:
            msg_lines.append("Uploaded files:")
            msg_lines.extend(f"- {name}" for name in saved_files)
        else:
            msg_lines.append("No files uploaded?")

        # Trigger USB image refresh
        try:
            proc = subprocess.run(
                [UPDATE_SCRIPT],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            msg_lines.append("")
            msg_lines.append("USB image refresh: OK")
        except subprocess.CalledProcessError as e:
            msg_lines.append("")
            msg_lines.append("USB image refresh: FAILED")
            msg_lines.append(f"Exit code: {e.returncode}")
            msg_lines.append(f"stderr: {e.stderr.strip()}")

        body = self._render_page("\n".join(msg_lines))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run():
    server_address = (HOST, PORT)
    httpd = HTTPServer(server_address, FileUploadHandler)
    print(f"Serving file upload UI on http://{HOST}:{PORT}")
    httpd.serve_forever()


if __name__ == "__main__":
    run()