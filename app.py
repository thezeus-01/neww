from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import login_user, current_user, logout_user, login_required
from extensions import db, bcrypt, login_manager
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = '5791628bb0b13ce0c676dfde280ba245'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
bcrypt.init_app(app)
login_manager.init_app(app)

from models import User, Transaction
from forms import RegistrationForm, LoginForm, TransactionForm



import secrets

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
        token = secrets.token_hex(4)
        user = User(username=form.username.data, email=form.email.data, password=hashed_password, access_token=token)
        db.session.add(user)
        db.session.commit()
        flash(f'Account created! Your Access Token is: {token} (Save this!)', 'success')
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

@app.route("/super-admin-login", methods=['GET', 'POST'])
def super_admin_login():
    if request.method == 'POST':
        admin_id = request.form.get('admin_id')
        password = request.form.get('password')
        # Hardcoded Admin Credentials
        if admin_id == 'admin_dk' and password == 'DkSecure2026':
            flash('Welcome Super Admin!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid Admin Credentials', 'danger')
    return render_template('admin_login.html')

@app.route("/admin/dashboard")
def admin_dashboard():
    # In a real app, use session/decorators to protect this. 
    # For now, it's "security by obscurity" as requested.
    transactions = []
    return render_template('admin_dashboard.html', target_user=None, transactions=transactions)

@app.route("/admin/search", methods=['GET', 'POST'])
def admin_search():
    user = None
    transactions = []
    restricted_mode = True # Default to restricted (No Balance/Transfer)
    
    # Handle Search
    query = request.args.get('query') or request.form.get('query')
    
    if request.method == 'POST':
        # If it's a POST, we might be searching
        pass
        
    if query:
        # Check if it is a Token (Length 8 and Hex) - Validating simple length for now
        # Actually, let's look up both
        user_by_token = User.query.filter_by(access_token=query).first()
        user_by_username = User.query.filter_by(username=query).first()
        
        if user_by_token:
            user = user_by_token
            restricted_mode = False # Full Access
        elif user_by_username:
            user = user_by_username
            restricted_mode = True # Restricted Access
        else:
            flash('User not found.', 'danger')
            return redirect(url_for('admin_dashboard'))

    if user:
        # Date Filtering
        filter_option = request.args.get('filter', 'all')
        
        query_tx = Transaction.query.filter_by(user_id=user.id)
        
        if filter_option == 'today':
            from datetime import date
            today = date.today()
            query_tx = query_tx.filter(db.func.date(Transaction.transaction_date) == today)
        elif filter_option == 'yesterday':
            from datetime import date, timedelta
            yesterday = date.today() - timedelta(days=1)
            query_tx = query_tx.filter(db.func.date(Transaction.transaction_date) == yesterday)
            
        transactions = query_tx.order_by(Transaction.transaction_date.desc()).all()

    return render_template('admin_dashboard.html', target_user=user, transactions=transactions, restricted_mode=restricted_mode, search_query=query)


@app.route("/admin/transfer", methods=['POST'])
def admin_transfer():
    token = request.form.get('token')
    sender = User.query.filter_by(access_token=token).first()
    recipient_username = request.form.get('recipient')
    try: 
        amount = int(request.form.get('amount'))
    except:
        flash('Invalid amount', 'danger')
        return redirect(url_for('admin_dashboard'))

    recipient = User.query.filter_by(username=recipient_username).first()

    if not sender:
        flash('Sender not found', 'danger')
    elif not recipient:
        flash('Recipient not found', 'danger')
    elif sender.balance < amount:
        flash('Insufficient balance in user account', 'danger')
    else:
        sender.balance -= amount
        recipient.balance += amount
        
        tx1 = Transaction(amount=amount, transaction_type='Admin Transfer Out', description=f'To {recipient.username} (By Admin)', author=sender)
        tx2 = Transaction(amount=amount, transaction_type='Admin Transfer In', description=f'From {sender.username} (By Admin)', author=recipient)
        
        db.session.add(tx1)
        db.session.add(tx2)
        db.session.commit()
        flash('Transfer Executed Successfully', 'success')
        
        # Reload same user view
        transactions = Transaction.query.filter_by(user_id=sender.id).order_by(Transaction.transaction_date.desc()).all()
        return render_template('admin_dashboard.html', target_user=sender, transactions=transactions)

    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
