from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, current_user, logout_user, login_required
from flask_bcrypt import Bcrypt
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = '5791628bb0b13ce0c676dfde280ba245'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

from models import User, Transaction
from forms import RegistrationForm, LoginForm, TransactionForm

@app.before_first_request
def create_tables():
    db.create_all()

@app.route("/")
@app.route("/home")
def home():
    return render_template('home.html')

@app.route("/register", methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_password = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        user = User(username=form.username.data, email=form.email.data, password=hashed_password)
        db.session.add(user)
        db.session.commit()
        flash('Your account has been created! You can now log in', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', title='Register', form=form)

@app.route("/login", methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and bcrypt.check_password_hash(user.password, form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Login Unsuccessful. Please check email and password', 'danger')
    return render_template('login.html', title='Login', form=form)

@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route("/dashboard")
@login_required
def dashboard():
    form = TransactionForm() # For modals
    transactions = Transaction.query.filter_by(user_id=current_user.id).order_by(Transaction.transaction_date.desc()).all()
    return render_template('dashboard.html', title='Dashboard', form=form, transactions=transactions)

@app.route("/deposit", methods=['POST'])
@login_required
def deposit():
    form = TransactionForm()
    if form.validate_on_submit():
        amount = form.amount.data
        current_user.balance += amount
        transaction = Transaction(amount=amount, transaction_type='Deposit', description='Cash Deposit', author=current_user)
        db.session.add(transaction)
        db.session.commit()
        flash(f'${amount} has been deposited!', 'success')
    else:
        flash('Error with deposit amount.', 'danger')
    return redirect(url_for('dashboard'))

@app.route("/withdraw", methods=['POST'])
@login_required
def withdraw():
    form = TransactionForm()
    if form.validate_on_submit():
        amount = form.amount.data
        if amount > current_user.balance:
            flash('Insufficient funds!', 'danger')
        else:
            current_user.balance -= amount
            transaction = Transaction(amount=amount, transaction_type='Widthdraw', description='Cash Withdraw', author=current_user)
            db.session.add(transaction)
            db.session.commit()
            flash(f'${amount} has been withdrawn!', 'success')
    else:
        flash('Error with withdrawal amount.', 'danger')
    return redirect(url_for('dashboard'))

@app.route("/transfer", methods=['POST'])
@login_required
def transfer():
    form = TransactionForm()
    if form.validate_on_submit():
        amount = form.amount.data
        recipient_username = request.form.get('recipient')
        recipient = User.query.filter_by(username=recipient_username).first()
        
        if not recipient:
            flash('Recipient does not exist.', 'danger')
        elif recipient == current_user:
            flash('You cannot transfer money to yourself.', 'danger')
        elif amount > current_user.balance:
            flash('Insufficient funds!', 'danger')
        else:
            # Deduct from Sender
            current_user.balance -= amount
            sender_tx = Transaction(amount=amount, transaction_type='Transfer Out', description=f'To {recipient.username}', author=current_user)
            db.session.add(sender_tx)
            
            # Add to Recipient
            recipient.balance += amount
            recipient_tx = Transaction(amount=amount, transaction_type='Transfer In', description=f'From {current_user.username}', author=recipient)
            db.session.add(recipient_tx)
            
            db.session.commit()
            flash(f'${amount} has been transferred to {recipient.username}!', 'success')
    else:
        flash('Error with transfer amount.', 'danger')
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    app.run(debug=True)
