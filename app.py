import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, session
from flask_session import Session
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

# ---------------- CONFIG ----------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "techzone.db")
UPLOAD_FOLDER = os.path.join(APP_DIR, "static", "uploads")
COVERS_FOLDER = os.path.join(APP_DIR, "static", "covers")
DEFAULT_COVER = "default_cover.jpg"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(COVERS_FOLDER, exist_ok=True)

ALLOWED_AUDIO = {"mp3", "wav", "ogg", "m4a"}
ALLOWED_VIDEO = {"mp4", "mov", "webm", "mkv"}

app = Flask(__name__)
app.secret_key = "techzone_secret_key_v1"
app.config["SESSION_TYPE"] = "filesystem"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["COVERS_FOLDER"] = COVERS_FOLDER
Session(app)

# ---------------- DB ----------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def criar_tabelas():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS musicas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            artista TEXT NOT NULL,
            ficheiro TEXT NOT NULL,
            capa TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            tipo TEXT NOT NULL,
            caminho TEXT NOT NULL
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # cria admin padrão
    c.execute("SELECT * FROM admin WHERE username = 'admin'")
    if not c.fetchone():
        c.execute("INSERT INTO admin (username, password) VALUES (?,?)",
                  ("admin", generate_password_hash("12345")))

    conn.commit()
    conn.close()

criar_tabelas()

# ---------------- Helpers ----------------
def allowed_extension(filename, allowed_set):
    if "." not in filename:
        return False
    return filename.rsplit(".", 1)[1].lower() in allowed_set

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

# ---------------- Rotas Públicas ----------------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/musicas")
def musicas():
    q = request.args.get("query", "")
    conn = get_db()
    c = conn.cursor()

    if q:
        c.execute("SELECT * FROM musicas WHERE titulo LIKE ?", ("%" + q + "%",))
    else:
        c.execute("SELECT * FROM musicas ORDER BY id DESC")

    rows = c.fetchall()
    conn.close()
    return render_template("musicas.html", musicas=rows, query=q)

@app.route("/videos")
def videos():
    q = request.args.get("query", "")
    conn = get_db()
    c = conn.cursor()

    if q:
        c.execute("SELECT * FROM videos WHERE titulo LIKE ?", ("%" + q + "%",))
    else:
        c.execute("SELECT * FROM videos ORDER BY id DESC")

    rows = c.fetchall()
    conn.close()
    return render_template("videos.html", videos=rows, query=q)

@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

@app.route("/covers/<path:filename>")
def covers(filename):
    return send_from_directory(app.config["COVERS_FOLDER"], filename)

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET","POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT * FROM admin WHERE username = ?", (username,))
        admin = c.fetchone()
        conn.close()

        if admin and check_password_hash(admin["password"], password):
            session["admin_logged_in"] = True
            session["admin_user"] = username
            return redirect(url_for("admin"))
        else:
            error = "Usuário ou senha incorretos"

    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# ---------------- ADMIN ----------------
@app.route("/admin")
@login_required
def admin():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM musicas ORDER BY id DESC")
    musicas = c.fetchall()
    c.execute("SELECT * FROM videos ORDER BY id DESC")
    videos = c.fetchall()
    conn.close()

    return render_template("admin.html", musicas=musicas, videos=videos)

# ---------------- UPLOAD MÚSICA ----------------
@app.route("/admin/upload-musica", methods=["POST"])
@login_required
def upload_musica():
    titulo = request.form.get("titulo")
    artista = request.form.get("artista")
    ficheiro = request.files.get("ficheiro")
    capa = request.files.get("capa")

    if not titulo or not artista or not ficheiro:
        flash("Preenche todos os campos!")
        return redirect(url_for("admin"))

    if not allowed_extension(ficheiro.filename, ALLOWED_AUDIO):
        flash("Formato inválido!")
        return redirect(url_for("admin"))

    filename_audio = secure_filename(ficheiro.filename)
    ficheiro.save(os.path.join(UPLOAD_FOLDER, filename_audio))

    # capa
    if capa and capa.filename != "":
        filename_capa = secure_filename(capa.filename)
        capa.save(os.path.join(COVERS_FOLDER, filename_capa))
    else:
        filename_capa = DEFAULT_COVER

    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO musicas (titulo, artista, ficheiro, capa) VALUES (?,?,?,?)",
              (titulo, artista, filename_audio, filename_capa))
    conn.commit()
    conn.close()

    flash("Música enviada!")
    return redirect(url_for("admin"))

# ---------------- DELETE MÚSICA ----------------
@app.route("/admin/delete-musica/<int:id>", methods=["POST"])
@login_required
def delete_musica(id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM musicas WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))

# ---------------- UPLOAD VÍDEO ----------------
@app.route("/admin/upload-video", methods=["POST"])
@login_required
def upload_video():
    titulo = request.form.get("titulo")
    tipo = request.form.get("tipo")
    ficheiro = request.files.get("ficheiro")
    youtube = request.form.get("youtube")

    if tipo == "ficheiro":
        if not ficheiro or ficheiro.filename == "":
            flash("Escolha um vídeo!")
            return redirect(url_for("admin"))

        if not allowed_extension(ficheiro.filename, ALLOWED_VIDEO):
            flash("Formato inválido!")
            return redirect(url_for("admin"))

        filename = secure_filename(ficheiro.filename)
        ficheiro.save(os.path.join(UPLOAD_FOLDER, filename))
        caminho = filename

    else:
        if not youtube:
            flash("Cole o link do YouTube!")
            return redirect(url_for("admin"))
        caminho = youtube

    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO videos (titulo, tipo, caminho) VALUES (?,?,?)",
              (titulo, tipo, caminho))
    conn.commit()
    conn.close()

    flash("Vídeo enviado!")
    return redirect(url_for("admin"))

# ---------------- DELETE VÍDEO ----------------
@app.route("/admin/delete-video/<int:id>", methods=["POST"])
@login_required
def delete_video(id):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM videos WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin"))

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
