from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os, shutil
from flask import Flask, render_template, send_from_directory, request, redirect, url_for, flash, abort
from werkzeug.utils import secure_filename

# Flask setup
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SECRET_KEY'] = 'supersecret'
db = SQLAlchemy(app)

# Flask-Login setup
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

# User model
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='user')  # 'admin' or 'user'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Ensure DB exists
with app.app_context():
    db.create_all()
    # Create default admin if not exists
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', password=generate_password_hash('admin123'), role='admin')
        db.session.add(admin)
        db.session.commit()

# File explorer settings
# BASE_DIR = os.path.abspath("files")
# os.makedirs(BASE_DIR, exist_ok=True)

# def list_files_recursive(base_path):
#     for root, dirs, files in os.walk(base_path):
#         for file in files:
#             full_path = os.path.join(root, file)
#             rel_path = os.path.relpath(full_path, base_path)
#             yield rel_path

BASE_DIR = os.path.expanduser("~")  # Change as needed

@app.route("/", methods=["GET", "POST"])
@app.route("/<path:subpath>", methods=["GET", "POST"])
@login_required
def index(subpath=""):
    full_path = os.path.join(BASE_DIR, subpath)

    # Security: stay inside BASE_DIR
    if not os.path.abspath(full_path).startswith(os.path.abspath(BASE_DIR)):
        abort(403)

    # Handle file upload
    if request.method == "POST" and "upload" in request.form:
        file = request.files.get("file")
        if file:
            filename = secure_filename(file.filename)
            file.save(os.path.join(full_path, filename))
            flash("File uploaded successfully!", "success")
        return redirect(url_for("index", subpath=subpath))

    # Handle delete
    if request.method == "POST" and "delete" in request.form:
        target = request.form.get("delete")
        target_path = os.path.join(full_path, target)
        try:
            if os.path.isdir(target_path):
                os.rmdir(target_path)  # Only deletes empty folders
            else:
                os.remove(target_path)
            flash("Deleted successfully!", "success")
        except Exception as e:
            flash(f"Error deleting: {e}", "danger")
        return redirect(url_for("index", subpath=subpath))

    # Handle rename
    if request.method == "POST" and "rename" in request.form:
        old_name = request.form.get("old_name")
        new_name = secure_filename(request.form.get("new_name"))
        try:
            os.rename(
                os.path.join(full_path, old_name),
                os.path.join(full_path, new_name)
            )
            flash("Renamed successfully!", "success")
        except Exception as e:
            flash(f"Error renaming: {e}", "danger")
        return redirect(url_for("index", subpath=subpath))

    # If it's a file, serve it
    if os.path.isfile(full_path):
        return send_from_directory(os.path.dirname(full_path), os.path.basename(full_path))

    search_query = request.args.get("search", "").lower()

    file_list = []
    if search_query:
        # Recursive search
        for root, dirs, files in os.walk(full_path):
            for name in dirs + files:
                if search_query in name.lower():
                    rel_path = os.path.relpath(os.path.join(root, name), BASE_DIR)
                    file_list.append({
                        "name": name,
                        "path": rel_path,
                        "is_dir": os.path.isdir(os.path.join(root, name))
                    })
    else:
        # Just current directory
        try:
            items = os.listdir(full_path)
        except PermissionError:
            abort(403, "Permission denied")

        for item in sorted(items):
            item_path = os.path.join(subpath, item)
            abs_path = os.path.join(BASE_DIR, item_path)
            file_list.append({
                "name": item,
                "path": item_path,
                "is_dir": os.path.isdir(abs_path)
            })

    return render_template(
        "index.html",
        files=file_list,
        parent=os.path.dirname(subpath),
        current=subpath,
        search_query=search_query
    )


@app.route('/upload', methods=['POST'])
@login_required
def upload():
    if current_user.role != 'admin':
        flash("Only admins can upload files.", "danger")
        return redirect(url_for('index'))
    f = request.files['file']
    if f:
        f.save(os.path.join(BASE_DIR, f.filename))
        flash('File uploaded successfully.', 'success')
    return redirect(url_for('index'))

@app.route('/delete/<path:filename>')
@login_required
def delete(filename):
    if current_user.role != 'admin':
        flash("Only admins can delete files.", "danger")
        return redirect(url_for('index'))
    path = os.path.join(BASE_DIR, filename)
    if os.path.exists(path):
        os.remove(path)
        flash('File deleted.', 'success')
    return redirect(url_for('index'))

@app.route('/rename/<path:filename>', methods=['POST'])
@login_required
def rename(filename):
    if current_user.role != 'admin':
        flash("Only admins can rename files.", "danger")
        return redirect(url_for('index'))
    new_name = request.form['new_name']
    old_path = os.path.join(BASE_DIR, filename)
    new_path = os.path.join(BASE_DIR, new_name)
    os.rename(old_path, new_path)
    flash('File renamed.', 'success')
    return redirect(url_for('index'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/user-management', methods=['GET', 'POST'])
@login_required
def user_management():
    if current_user.role != 'admin':
        flash("Only admins can manage users.", "danger")
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        if not User.query.filter_by(username=username).first():
            new_user = User(username=username, password=generate_password_hash(password), role=role)
            db.session.add(new_user)
            db.session.commit()
            flash("User created successfully.", "success")
        else:
            flash("Username already exists.", "danger")

    users = User.query.all()
    return render_template('user_management.html', users=users)

# delete user
@app.route('/admin/delete_user/<int:user_id>', methods=['POST', 'GET'])
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('index'))

    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    flash('User deleted successfully.', 'success')
    return redirect(url_for('user_management'))


@app.route('/download/<path:filename>')
@login_required
def download(filename):
    return send_from_directory(BASE_DIR, filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True)
