import http.server
import socketserver
import os
import json
import smtplib
import random
from email.mime.text import MIMEText
from urllib.parse import parse_qs, urlparse
import cgi

PORT = 8000
HOST = "0.0.0.0"
USER_FILE = "users.json"
UPLOAD_DIR = "uploads"
OTP_STORE = {}

# Replace with your Gmail credentials
SENDER_EMAIL = "your_gmail@gmail.com"
SENDER_PASS = "your_app_password"

if not os.path.exists(USER_FILE):
    with open(USER_FILE, "w") as f:
        json.dump([], f)

if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

class StorageHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/delete"):
            params = parse_qs(urlparse(self.path).query)
            phone = params.get("phone", [""])[0]
            filename = params.get("file", [""])[0]
            return self.handle_delete(phone, filename)

        if self.path.startswith("/download"):
            params = parse_qs(urlparse(self.path).query)
            phone = params.get("phone", [""])[0]
            filename = params.get("file", [""])[0]
            return self.handle_download(phone, filename)

        if self.path == "/":
            self.path = "login.html"
        elif self.path == "/register":
            self.path = "register.html"
        else:
            return super().do_GET()
        return super().do_GET()

    def do_POST(self):
        if self.path == "/send_otp":
            self.handle_send_otp()
        elif self.path == "/register":
            self.handle_register()
        elif self.path == "/login":
            self.handle_login()
        elif self.path.startswith("/upload"):
            self.handle_upload()

    # ✅ Send OTP
    def handle_send_otp(self):
        length = int(self.headers['Content-Length'])
        data = parse_qs(self.rfile.read(length).decode())
        email = data.get("email", [""])[0]

        otp = str(random.randint(100000, 999999))
        OTP_STORE[email] = otp

        msg = MIMEText(f"Your OTP is: {otp}")
        msg["Subject"] = "Registration OTP"
        msg["From"] = SENDER_EMAIL
        msg["To"] = email

        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(SENDER_EMAIL, SENDER_PASS)
                server.send_message(msg)
            self.respond("✅ OTP sent to your email. Enter it to register.")
        except Exception as e:
            self.respond(f"❌ Failed to send OTP: {e}")

    # ✅ Register User
    def handle_register(self):
        length = int(self.headers['Content-Length'])
        data = parse_qs(self.rfile.read(length).decode())

        username = data.get("username", [""])[0]
        phone = data.get("phone", [""])[0]
        email = data.get("email", [""])[0]
        password = data.get("password", [""])[0]
        otp_entered = data.get("otp", [""])[0]

        if OTP_STORE.get(email) != otp_entered:
            self.respond("❌ Invalid OTP. Try again.")
            return

        with open(USER_FILE, "r+") as f:
            users = json.load(f)
            if any(u["phone"] == phone for u in users):
                self.respond("⚠️ Phone already registered.")
                return
            users.append({"username": username, "phone": phone, "email": email, "password": password})
            f.seek(0)
            json.dump(users, f)
            f.truncate()
        OTP_STORE.pop(email, None)
        self.respond("✅ Registration successful. <a href='/'>Login</a>")

    # ✅ Login
    def handle_login(self):
        length = int(self.headers['Content-Length'])
        data = parse_qs(self.rfile.read(length).decode())
        phone = data.get("phone", [""])[0]
        password = data.get("password", [""])[0]

        with open(USER_FILE, "r") as f:
            users = json.load(f)
            user = next((u for u in users if u["phone"] == phone and u["password"] == password), None)

        if user:
            self.show_upload_page(phone)
        else:
            self.respond("❌ Invalid phone or password. <a href='/'>Try again</a>")

    # ✅ Upload Page
    def show_upload_page(self, phone):
        user_dir = os.path.join(UPLOAD_DIR, phone)
        if not os.path.exists(user_dir):
            os.makedirs(user_dir)

        files = os.listdir(user_dir)
        file_links = ""
        for f in files:
            size_kb = round(os.path.getsize(os.path.join(user_dir, f)) / 1024, 2)
            file_links += f"<li>{f} ({size_kb} KB) | <a href='/uploads/{phone}/{f}' target='_blank'>View</a> | <a href='/download?phone={phone}&file={f}'>Download</a> | <a href='/delete?phone={phone}&file={f}'>Delete</a></li>"

        html = f"""
        <html><body>
        <h2>Welcome {phone}</h2>
        <form action="/upload?phone={phone}" method="post" enctype="multipart/form-data">
          <input type="file" name="file" multiple required>
          <button type="submit">Upload</button>
        </form>
        <h3>Your Files:</h3>
        <ul>{file_links if files else "<li>No files uploaded</li>"}</ul>
        </body></html>
        """
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(html.encode())

    # ✅ Handle Upload
    def handle_upload(self):
        phone = parse_qs(urlparse(self.path).query).get("phone", [""])[0]

        ctype, pdict = cgi.parse_header(self.headers.get('Content-Type'))
        if ctype == 'multipart/form-data':
            pdict['boundary'] = bytes(pdict['boundary'], "utf-8")
            pdict['CONTENT-LENGTH'] = int(self.headers.get('Content-Length'))
            fields = cgi.parse_multipart(self.rfile, pdict)
            files = fields.get("file")

            user_dir = os.path.join(UPLOAD_DIR, phone)
            if not os.path.exists(user_dir):
                os.makedirs(user_dir)

            for i, file_content in enumerate(files):
                filename = f"file_{i+1}_{len(os.listdir(user_dir))+1}"
                with open(os.path.join(user_dir, filename), "wb") as f:
                    f.write(file_content)

        self.show_upload_page(phone)

    # ✅ Delete File
    def handle_delete(self, phone, filename):
        path = os.path.join(UPLOAD_DIR, phone, filename)
        if os.path.exists(path):
            os.remove(path)
        self.show_upload_page(phone)

    # ✅ Download File
    def handle_download(self, phone, filename):
        path = os.path.join(UPLOAD_DIR, phone, filename)
        if os.path.exists(path):
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.end_headers()
            with open(path, "rb") as f:
                self.wfile.write(f.read())
        else:
            self.respond("❌ File not found.")

    def respond(self, msg):
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(f"<html><body><h3>{msg}</h3></body></html>".encode())

os.chdir(os.path.dirname(os.path.abspath(__file__)))
with socketserver.TCPServer((HOST, PORT), StorageHandler) as httpd:
    print(f"🚀 Server running at http://{HOST}:{PORT}")
    httpd.serve_forever()
