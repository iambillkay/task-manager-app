from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin, login_user, LoginManager, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime

# ----------------- APP SETUP -----------------
app = Flask(__name__)
app.config['SECRET_KEY'] = "supersecretkey"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['UPLOAD_FOLDER'] = 'uploads'
db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

if not os.path.exists('uploads'):
    os.makedirs('uploads')

# ----------------- MODELS -----------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), nullable=False, unique=True)
    password = db.Column(db.String(150), nullable=False)
    tasks = db.relationship('Task', backref='user', lazy=True)
    comments = db.relationship('Comment', backref='user', lazy=True)

class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(200), nullable=False)
    complete = db.Column(db.Boolean, default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    deadline = db.Column(db.Date, nullable=True)
    priority = db.Column(db.String(10), nullable=False, default='medium')  # high, medium, low
    category = db.Column(db.String(50), nullable=True)
    color = db.Column(db.String(20), nullable=True)
    reminder = db.Column(db.DateTime, nullable=True)
    attachment = db.Column(db.String(200), nullable=True)
    subtasks = db.relationship('Subtask', backref='task', lazy=True)
    comments = db.relationship('Comment', backref='task', lazy=True)

class Subtask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(200), nullable=False)
    complete = db.Column(db.Boolean, default=False)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))

# ----------------- LOGIN -----------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ----------------- ROUTES -----------------
@app.route('/')
@login_required
def index():
    query = Task.query.filter_by(user_id=current_user.id)
    search = request.args.get('search')
    sort = request.args.get('sort')
    category = request.args.get('category')

    if search:
        query = query.filter(Task.content.ilike(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)

    if sort == 'deadline':
        tasks = query.order_by(Task.deadline.asc()).all()
    elif sort == 'priority':
        priority_order = {"high": 1, "medium": 2, "low": 3}
        tasks = sorted(query.all(), key=lambda t: priority_order.get(t.priority, 2))
    else:
        tasks = query.order_by(Task.id.desc()).all()

    categories = db.session.query(Task.category).filter_by(user_id=current_user.id).distinct().all()
    # Build subtasks and comments dicts for template
    subtasks = {t.id: t.subtasks for t in tasks}
    comments = {t.id: t.comments for t in tasks}
    return render_template(
        'index.html',
        tasks=tasks,
        categories=[c[0] for c in categories if c[0]],
        subtasks=subtasks,
        comments=comments
    )

@app.route('/add', methods=['POST'])
@login_required
def add():
    content = request.form.get('content')
    deadline = request.form.get('deadline')
    priority = request.form.get('priority')
    category = request.form.get('category')
    color = request.form.get('color')
    reminder = request.form.get('reminder')
    file = request.files.get('attachment')

    deadline_date = datetime.strptime(deadline, '%Y-%m-%d').date() if deadline else None
    reminder_dt = datetime.strptime(reminder, '%Y-%m-%dT%H:%M') if reminder else None

    attachment_filename = None
    if file and file.filename != '':
        attachment_filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], attachment_filename))

    if content:
        new_task = Task(
            content=content,
            user_id=current_user.id,
            deadline=deadline_date,
            priority=priority if priority else 'medium',
            category=category,
            color=color,
            reminder=reminder_dt,
            attachment=attachment_filename
        )
        db.session.add(new_task)
        db.session.commit()
        flash("Task added successfully!")

    return redirect(url_for('index'))

@app.route('/complete/<int:id>')
@login_required
def complete(id):
    task = Task.query.get_or_404(id)
    if task.user_id != current_user.id:
        flash("Unauthorized action")
        return redirect(url_for('index'))

    task.complete = not task.complete
    db.session.commit()
    flash("Task status updated!")
    return redirect(url_for('index'))

@app.route('/delete/<int:id>')
@login_required
def delete(id):
    task = Task.query.get_or_404(id)
    if task.user_id != current_user.id:
        flash("Unauthorized action")
        return redirect(url_for('index'))

    db.session.delete(task)
    db.session.commit()
    flash("Task deleted successfully!")
    return redirect(url_for('index'))

@app.route('/add_subtask/<int:task_id>', methods=['POST'])
@login_required
def add_subtask(task_id):
    content = request.form.get('subtask_content')
    task = Task.query.get_or_404(task_id)
    if task.user_id != current_user.id:
        flash("Unauthorized action")
        return redirect(url_for('index'))

    if content:
        new_subtask = Subtask(content=content, task_id=task_id)
        db.session.add(new_subtask)
        db.session.commit()
        flash("Subtask added!")
    return redirect(url_for('index'))

@app.route('/add_comment/<int:task_id>', methods=['POST'])
@login_required
def add_comment(task_id):
    content = request.form.get('comment_content')
    task = Task.query.get_or_404(task_id)
    if task.user_id != current_user.id:
        flash("Unauthorized action")
        return redirect(url_for('index'))

    if content:
        new_comment = Comment(
            content=content,
            created_at=datetime.utcnow(),
            user_id=current_user.id,
            task_id=task_id
        )
        db.session.add(new_comment)
        db.session.commit()
        flash("Comment added!")
    return redirect(url_for('index'))

@app.route('/calendar')
@login_required
def calendar():
    from collections import defaultdict
    tasks = Task.query.filter_by(user_id=current_user.id).all()
    calendar_tasks = defaultdict(list)
    for t in tasks:
        if t.deadline:
            calendar_tasks[str(t.deadline)].append(t)
    return render_template('calendar.html', calendar_tasks=calendar_tasks)

# ----------------- AUTH -----------------
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form.get("username")
        password = request.form.get("password")
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('index'))
        flash("Invalid credentials")
    return render_template("login.html")

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form.get("username")
        password = request.form.get("password")
        hashed_pw = generate_password_hash(password, method="sha256")
        new_user = User(username=username, password=hashed_pw)
        db.session.add(new_user)
        db.session.commit()
        flash("Account created! Please log in.")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

# ----------------- MAIN -----------------
if __name__ == "__main__":
    if not os.path.exists("database.db"):
        with app.app_context():
            db.create_all()
    app.run(debug=True)
