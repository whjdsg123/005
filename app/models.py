from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, login_manager

class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.String(256))
    users = db.relationship('User', backref='role', lazy='dynamic')
    
    def __repr__(self):
        return f'<Role {self.name}>'

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128))
    email = db.Column(db.String(120), unique=True, nullable=False)
    name = db.Column(db.String(64), nullable=False)
    phone = db.Column(db.String(20))
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    borrow_records = db.relationship('BorrowRecord', backref='user', lazy='dynamic')
    book_recommendations = db.relationship('BookRecommendation', backref='user', lazy='dynamic')
    digital_works = db.relationship('DigitalWork', backref='user', lazy='dynamic')
    reservations = db.relationship('Reservation', backref='user', lazy='dynamic')
    seat_reservations = db.relationship('SeatReservation', backref='user', lazy='dynamic')
    sent_messages = db.relationship('Message', foreign_keys='Message.sender_id', backref='sender', lazy='dynamic')
    received_messages = db.relationship('Message', foreign_keys='Message.recipient_id', backref='recipient', lazy='dynamic')
    
    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def verify_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role.name == 'admin' if self.role else False
    
    def is_librarian(self):
        return self.role.name in ['admin', 'librarian'] if self.role else False
    
    def __repr__(self):
        return f'<User {self.username}>'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class BookCategory(db.Model):
    __tablename__ = 'book_categories'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, nullable=False)
    name = db.Column(db.String(128), nullable=False)
    description = db.Column(db.Text)
    parent_id = db.Column(db.Integer, db.ForeignKey('book_categories.id'))
    
    children = db.relationship('BookCategory', backref=db.backref('parent', remote_side=[id]))
    books = db.relationship('Book', backref='category', lazy='dynamic')
    
    def __repr__(self):
        return f'<BookCategory {self.name}>'

class Book(db.Model):
    __tablename__ = 'books'
    id = db.Column(db.Integer, primary_key=True)
    isbn = db.Column(db.String(13), unique=True, nullable=False, index=True)
    title = db.Column(db.String(256), nullable=False, index=True)
    author = db.Column(db.String(128), nullable=False, index=True)
    publisher = db.Column(db.String(128))
    publish_date = db.Column(db.Date)
    category_id = db.Column(db.Integer, db.ForeignKey('book_categories.id'))
    price = db.Column(db.Numeric(10, 2))
    pages = db.Column(db.Integer)
    description = db.Column(db.Text)
    cover_image = db.Column(db.String(256))
    total_copies = db.Column(db.Integer, default=1)
    available_copies = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='available')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    marc_data = db.relationship('MARCData', backref='book', uselist=False, lazy=True)
    borrow_records = db.relationship('BorrowRecord', backref='book', lazy='dynamic')
    book_reservations = db.relationship('BookReservation', backref='book', lazy='dynamic')
    
    def __repr__(self):
        return f'<Book {self.title}>'

class MARCData(db.Model):
    __tablename__ = 'marc_data'
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    marc_record = db.Column(db.Text, nullable=False)
    control_number = db.Column(db.String(64), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<MARCData {self.control_number}>'

class BookRecommendation(db.Model):
    __tablename__ = 'book_recommendations'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    isbn = db.Column(db.String(13))
    title = db.Column(db.String(256), nullable=False)
    author = db.Column(db.String(128))
    publisher = db.Column(db.String(128))
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    review_comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<BookRecommendation {self.title}>'

class PurchaseOrder(db.Model):
    __tablename__ = 'purchase_orders'
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(32), unique=True, nullable=False, index=True)
    isbn = db.Column(db.String(13), nullable=False)
    title = db.Column(db.String(256), nullable=False)
    author = db.Column(db.String(128))
    publisher = db.Column(db.String(128))
    category_id = db.Column(db.Integer, db.ForeignKey('book_categories.id'))
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    budget_id = db.Column(db.Integer, db.ForeignKey('budgets.id'))
    supplier = db.Column(db.String(128))
    status = db.Column(db.String(20), default='pending')
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    received_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<PurchaseOrder {self.order_number}>'

class BorrowRecord(db.Model):
    __tablename__ = 'borrow_records'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    borrow_date = db.Column(db.DateTime, default=datetime.utcnow)
    due_date = db.Column(db.DateTime, nullable=False)
    return_date = db.Column(db.DateTime)
    renew_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='borrowed')
    fine_amount = db.Column(db.Numeric(10, 2), default=0)
    fine_paid = db.Column(db.Boolean, default=False)
    
    def __repr__(self):
        return f'<BorrowRecord {self.id}>'

class BookReservation(db.Model):
    __tablename__ = 'book_reservations'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    reservation_date = db.Column(db.DateTime, default=datetime.utcnow)
    expiry_date = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='pending')
    notified_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<BookReservation {self.id}>'

class BookDiscard(db.Model):
    __tablename__ = 'book_discards'
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    discard_reason = db.Column(db.Text, nullable=False)
    discard_date = db.Column(db.DateTime, default=datetime.utcnow)
    processed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    approval_status = db.Column(db.String(20), default='pending')
    approved_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    approved_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<BookDiscard {self.id}>'

class Budget(db.Model):
    __tablename__ = 'budgets'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    fiscal_year = db.Column(db.Integer, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('book_categories.id'))
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    used_amount = db.Column(db.Numeric(10, 2), default=0)
    frozen_amount = db.Column(db.Numeric(10, 2), default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_available_amount(self):
        return self.total_amount - self.used_amount - self.frozen_amount
    
    def can_afford(self, amount):
        return self.get_available_amount() >= amount
    
    def freeze(self, amount):
        if self.can_afford(amount):
            self.frozen_amount += amount
            return True
        return False
    
    def unfreeze(self, amount):
        if self.frozen_amount >= amount:
            self.frozen_amount -= amount
            return True
        return False
    
    def use(self, amount):
        if self.frozen_amount >= amount:
            self.frozen_amount -= amount
            self.used_amount += amount
            return True
        elif self.get_available_amount() >= amount:
            self.used_amount += amount
            return True
        return False
    
    def __repr__(self):
        return f'<Budget {self.name}>'

class DigitalWork(db.Model):
    __tablename__ = 'digital_works'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    work_type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(256), nullable=False)
    content = db.Column(db.Text, nullable=False)
    book_isbn = db.Column(db.String(13))
    book_title = db.Column(db.String(256))
    status = db.Column(db.String(20), default='pending')
    plagiarism_score = db.Column(db.Float)
    plagiarism_details = db.Column(db.Text)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    review_comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<DigitalWork {self.title}>'

class StudyRoom(db.Model):
    __tablename__ = 'study_rooms'
    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(32), unique=True, nullable=False)
    name = db.Column(db.String(128), nullable=False)
    capacity = db.Column(db.Integer, default=4)
    floor = db.Column(db.Integer)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    min_people = db.Column(db.Integer, default=1)
    max_reservation_hours = db.Column(db.Integer, default=4)
    
    reservations = db.relationship('Reservation', backref='room', lazy='dynamic')
    
    def __repr__(self):
        return f'<StudyRoom {self.room_number}>'

class Reservation(db.Model):
    __tablename__ = 'reservations'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('study_rooms.id'), nullable=False)
    reservation_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    number_of_people = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='reserved')
    check_in_time = db.Column(db.DateTime)
    check_out_time = db.Column(db.DateTime)
    actual_duration = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Reservation {self.id}>'

class Seat(db.Model):
    __tablename__ = 'seats'
    id = db.Column(db.Integer, primary_key=True)
    seat_number = db.Column(db.String(32), unique=True, nullable=False)
    floor = db.Column(db.Integer)
    area = db.Column(db.String(64))
    is_active = db.Column(db.Boolean, default=True)
    has_power = db.Column(db.Boolean, default=False)
    has_network = db.Column(db.Boolean, default=False)
    
    reservations = db.relationship('SeatReservation', backref='seat', lazy='dynamic')
    
    def __repr__(self):
        return f'<Seat {self.seat_number}>'

class SeatReservation(db.Model):
    __tablename__ = 'seat_reservations'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    seat_id = db.Column(db.Integer, db.ForeignKey('seats.id'), nullable=False)
    reservation_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), default='reserved')
    check_in_time = db.Column(db.DateTime)
    check_out_time = db.Column(db.DateTime)
    actual_duration = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<SeatReservation {self.id}>'

class Message(db.Model):
    __tablename__ = 'messages'
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject = db.Column(db.String(256), nullable=False)
    body = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), default='notification')
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime)
    is_sent = db.Column(db.Boolean, default=False)
    sent_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    related_type = db.Column(db.String(32))
    related_id = db.Column(db.Integer)
    
    def __repr__(self):
        return f'<Message {self.subject}>'

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(256), nullable=False)
    content = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(20), default='info')
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime)
    action_url = db.Column(db.String(256))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Notification {self.title}>'
