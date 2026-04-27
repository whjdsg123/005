from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.models import Book, BorrowRecord, BookReservation, Notification, StudyRoom, Seat, BookRecommendation, DigitalWork, Reservation

main = Blueprint('main', __name__)

@main.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html')

@main.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_librarian():
        return librarian_dashboard()
    return reader_dashboard()

def librarian_dashboard():
    pending_recommendations = BookRecommendation.query.filter_by(status='pending').count()
    pending_works = DigitalWork.query.filter_by(status='pending').count()
    active_borrows = BorrowRecord.query.filter_by(status='borrowed').count()
    today_reservations = Reservation.query.filter(
        Reservation.reservation_date == datetime.utcnow().date()
    ).count()
    
    recent_borrows = BorrowRecord.query.order_by(
        BorrowRecord.borrow_date.desc()
    ).limit(10).all()
    
    pending_notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).order_by(Notification.created_at.desc()).limit(5).all()
    
    return render_template('librarian/dashboard.html',
                          pending_recommendations=pending_recommendations,
                          pending_works=pending_works,
                          active_borrows=active_borrows,
                          today_reservations=today_reservations,
                          recent_borrows=recent_borrows,
                          pending_notifications=pending_notifications)

def reader_dashboard():
    active_borrows = BorrowRecord.query.filter_by(
        user_id=current_user.id,
        status='borrowed'
    ).all()
    
    my_reservations = BookReservation.query.filter_by(
        user_id=current_user.id
    ).order_by(BookReservation.reservation_date.desc()).limit(5).all()
    
    pending_notifications = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).order_by(Notification.created_at.desc()).limit(5).all()
    
    recent_works = DigitalWork.query.filter_by(
        user_id=current_user.id
    ).order_by(DigitalWork.created_at.desc()).limit(5).all()
    
    return render_template('reader/dashboard.html',
                          active_borrows=active_borrows,
                          my_reservations=my_reservations,
                          pending_notifications=pending_notifications,
                          recent_works=recent_works,
                          now=datetime.utcnow())
