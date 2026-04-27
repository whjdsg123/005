from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import (
    Book, BookRecommendation, BookAcquisition, BorrowRecord,
    BookReservation, BookWeeding, Budget, User
)
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from flask import current_app
from app.services.notification_service import notification_service

books = Blueprint('books', __name__)

# 图书荐购模块
@books.route('/recommendations', methods=['POST'])
@jwt_required()
def create_recommendation():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    if not data or 'title' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    recommendation = BookRecommendation(
        user_id=current_user['id'],
        title=data['title'],
        author=data.get('author'),
        isbn=data.get('isbn'),
        publisher=data.get('publisher'),
        category=data.get('category'),
        reason=data.get('reason')
    )
    
    db.session.add(recommendation)
    db.session.flush()
    
    notification_service.create_review_todo_for_editors(recommendation=recommendation)
    
    db.session.commit()
    
    return jsonify({
        'message': '荐购申请提交成功，已通知审核人员',
        'recommendation': recommendation.to_dict()
    }), 201

@books.route('/recommendations', methods=['GET'])
@jwt_required()
def get_recommendations():
    current_user = get_jwt_identity()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = BookRecommendation.query
    if current_user['user_type'] == 'reader':
        query = query.filter_by(user_id=current_user['id'])
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BookRecommendation.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'recommendations': [r.to_dict() for r in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@books.route('/recommendations/<int:id>', methods=['GET'])
@jwt_required()
def get_recommendation(id):
    current_user = get_jwt_identity()
    recommendation = BookRecommendation.query.get_or_404(id)
    
    if current_user['user_type'] == 'reader' and recommendation.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    return jsonify(recommendation.to_dict()), 200

@books.route('/recommendations/<int:id>/review', methods=['PUT'])
@jwt_required()
def review_recommendation(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    recommendation = BookRecommendation.query.get_or_404(id)
    data = request.get_json()
    
    if not data or 'status' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    if data['status'] not in ['approved', 'rejected']:
        return jsonify({'error': '无效的状态值'}), 400
    
    recommendation.status = data['status']
    if data['status'] == 'rejected' and 'rejection_reason' in data:
        recommendation.rejection_reason = data['rejection_reason']
    
    notification_service.send_recommendation_result_notice(recommendation)
    
    db.session.commit()
    
    return jsonify({
        'message': '审核完成，已通知申请人',
        'recommendation': recommendation.to_dict()
    }), 200

# 图书编目模块
@books.route('/books', methods=['POST'])
@jwt_required()
def create_book():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'title' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    if 'isbn' in data and data['isbn']:
        if Book.query.filter_by(isbn=data['isbn']).first():
            return jsonify({'error': 'ISBN已存在'}), 400
    
    book = Book(
        title=data['title'],
        author=data.get('author'),
        isbn=data.get('isbn'),
        publisher=data.get('publisher'),
        category=data.get('category'),
        sub_category=data.get('sub_category'),
        call_number=data.get('call_number'),
        copy_number=data.get('copy_number', 1),
        available_copies=data.get('available_copies', 1),
        price=data.get('price'),
        description=data.get('description'),
        marc_data=data.get('marc_data')
    )
    
    db.session.add(book)
    db.session.commit()
    
    pending_reservations = BookReservation.query.filter(
        BookReservation.book_id == book.id,
        BookReservation.status == 'pending'
    ).order_by(BookReservation.created_at).all()
    
    for reservation in pending_reservations:
        if book.available_copies > 0:
            reservation.status = 'available'
            reservation.expire_date = datetime.utcnow() + timedelta(days=3)
            book.available_copies -= 1
            notification_service.send_reservation_available_notice(reservation)
    
    db.session.commit()
    
    return jsonify({
        'message': '图书添加成功',
        'book': book.to_dict()
    }), 201

@books.route('/books', methods=['GET'])
def get_books():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    keyword = request.args.get('keyword')
    category = request.args.get('category')
    status = request.args.get('status')
    
    query = Book.query
    if keyword:
        query = query.filter(
            (Book.title.contains(keyword)) |
            (Book.author.contains(keyword)) |
            (Book.isbn.contains(keyword))
        )
    if category:
        query = query.filter_by(category=category)
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Book.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'books': [book.to_dict() for book in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@books.route('/books/<int:id>', methods=['GET'])
def get_book(id):
    book = Book.query.get_or_404(id)
    return jsonify(book.to_dict()), 200

@books.route('/books/<int:id>', methods=['PUT'])
@jwt_required()
def update_book(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    book = Book.query.get_or_404(id)
    data = request.get_json()
    
    if 'isbn' in data and data['isbn'] != book.isbn:
        if Book.query.filter_by(isbn=data['isbn']).first():
            return jsonify({'error': 'ISBN已存在'}), 400
    
    for key in ['title', 'author', 'isbn', 'publisher', 'category', 'sub_category',
                'call_number', 'copy_number', 'available_copies', 'price', 'description',
                'marc_data', 'status']:
        if key in data:
            setattr(book, key, data[key])
    
    db.session.commit()
    
    return jsonify({
        'message': '图书信息更新成功',
        'book': book.to_dict()
    }), 200

# 图书借阅模块
@books.route('/borrow', methods=['POST'])
@jwt_required()
def borrow_book():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    if not data or 'book_id' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    book = Book.query.get_or_404(data['book_id'])
    
    if book.available_copies <= 0:
        return jsonify({'error': '该书暂无可用副本'}), 400
    
    active_borrows = BorrowRecord.query.filter_by(
        user_id=current_user['id'],
        status='borrowed'
    ).count()
    
    if active_borrows >= current_app.config['MAX_BORROW_BOOKS']:
        return jsonify({'error': f'借阅数量已达上限({current_app.config["MAX_BORROW_BOOKS"]}本)'}), 400
    
    existing_borrow = BorrowRecord.query.filter_by(
        user_id=current_user['id'],
        book_id=data['book_id'],
        status='borrowed'
    ).first()
    
    if existing_borrow:
        return jsonify({'error': '您已借阅该书'}), 400
    
    due_date = datetime.utcnow() + relativedelta(days=current_app.config['BORROW_DAYS'])
    
    borrow_record = BorrowRecord(
        user_id=current_user['id'],
        book_id=data['book_id'],
        due_date=due_date
    )
    
    book.available_copies -= 1
    
    db.session.add(borrow_record)
    db.session.commit()
    
    return jsonify({
        'message': '借阅成功',
        'borrow_record': borrow_record.to_dict(),
        'due_date': due_date.strftime('%Y-%m-%d')
    }), 201

@books.route('/borrow/me', methods=['GET'])
@jwt_required()
def get_my_borrows():
    current_user = get_jwt_identity()
    status = request.args.get('status')
    
    query = BorrowRecord.query.filter_by(user_id=current_user['id'])
    if status:
        query = query.filter_by(status=status)
    
    borrows = query.order_by(BorrowRecord.borrow_date.desc()).all()
    
    return jsonify([borrow.to_dict() for borrow in borrows]), 200

@books.route('/borrow/<int:id>/renew', methods=['POST'])
@jwt_required()
def renew_book(id):
    current_user = get_jwt_identity()
    borrow_record = BorrowRecord.query.get_or_404(id)
    
    if borrow_record.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    if borrow_record.status != 'borrowed':
        return jsonify({'error': '该书未在借阅中'}), 400
    
    if borrow_record.renewal_count >= 2:
        return jsonify({'error': '续借次数已达上限'}), 400
    
    if datetime.utcnow() > borrow_record.due_date:
        return jsonify({'error': '已过续借期限'}), 400
    
    old_due_date = borrow_record.due_date
    borrow_record.due_date = borrow_record.due_date + relativedelta(days=current_app.config['RENEW_DAYS'])
    borrow_record.renewal_count += 1
    
    db.session.commit()
    
    return jsonify({
        'message': '续借成功',
        'borrow_record': borrow_record.to_dict(),
        'old_due_date': old_due_date.strftime('%Y-%m-%d'),
        'new_due_date': borrow_record.due_date.strftime('%Y-%m-%d')
    }), 200

@books.route('/borrow/<int:id>/return', methods=['POST'])
@jwt_required()
def return_book(id):
    current_user = get_jwt_identity()
    borrow_record = BorrowRecord.query.get_or_404(id)
    
    if current_user['user_type'] not in ['librarian', 'admin'] and borrow_record.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    if borrow_record.status != 'borrowed':
        return jsonify({'error': '该书未在借阅中'}), 400
    
    borrow_record.status = 'returned'
    borrow_record.return_date = datetime.utcnow()
    
    book = Book.query.get(borrow_record.book_id)
    if book:
        book.available_copies += 1
        
        pending_reservations = BookReservation.query.filter(
            BookReservation.book_id == book.id,
            BookReservation.status == 'pending'
        ).order_by(BookReservation.created_at).all()
        
        for reservation in pending_reservations:
            if book.available_copies > 0:
                reservation.status = 'available'
                reservation.expire_date = datetime.utcnow() + timedelta(days=3)
                book.available_copies -= 1
                notification_service.send_reservation_available_notice(reservation)
    
    db.session.commit()
    
    return jsonify({
        'message': '归还成功',
        'borrow_record': borrow_record.to_dict()
    }), 200

# 图书预约模块
@books.route('/reservation', methods=['POST'])
@jwt_required()
def reserve_book():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    if not data or 'book_id' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    book = Book.query.get_or_404(data['book_id'])
    
    if book.available_copies > 0:
        return jsonify({'error': '该书有可用副本，无需预约'}), 400
    
    existing_reservation = BookReservation.query.filter_by(
        user_id=current_user['id'],
        book_id=data['book_id'],
        status='pending'
    ).first()
    
    if existing_reservation:
        return jsonify({'error': '您已预约该书'}), 400
    
    reservation = BookReservation(
        user_id=current_user['id'],
        book_id=data['book_id']
    )
    
    db.session.add(reservation)
    db.session.commit()
    
    return jsonify({
        'message': '预约成功，图书到馆后将通知您',
        'reservation': reservation.to_dict()
    }), 201

@books.route('/reservations/me', methods=['GET'])
@jwt_required()
def get_my_reservations():
    current_user = get_jwt_identity()
    status = request.args.get('status')
    
    query = BookReservation.query.filter_by(user_id=current_user['id'])
    if status:
        query = query.filter_by(status=status)
    
    reservations = query.order_by(BookReservation.reservation_date.desc()).all()
    
    return jsonify([r.to_dict() for r in reservations]), 200

@books.route('/reservations/<int:id>/cancel', methods=['POST'])
@jwt_required()
def cancel_reservation(id):
    current_user = get_jwt_identity()
    reservation = BookReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status not in ['pending', 'available']:
        return jsonify({'error': '该预约无法取消'}), 400
    
    if reservation.status == 'available':
        book = Book.query.get(reservation.book_id)
        if book:
            book.available_copies += 1
    
    reservation.status = 'cancelled'
    db.session.commit()
    
    return jsonify({
        'message': '预约已取消',
        'reservation': reservation.to_dict()
    }), 200

# 图书剔旧模块
@books.route('/weeding', methods=['POST'])
@jwt_required()
def create_weeding():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'book_id' not in data or 'reason' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    book = Book.query.get_or_404(data['book_id'])
    
    if book.available_copies != book.copy_number:
        return jsonify({'error': '该书仍有副本在借阅中，无法剔旧'}), 400
    
    weeding = BookWeeding(
        book_id=data['book_id'],
        reason=data['reason'],
        status='pending'
    )
    
    db.session.add(weeding)
    db.session.flush()
    
    notification_service.create_review_todo_for_editors()
    
    db.session.commit()
    
    return jsonify({
        'message': '剔旧申请提交成功，已通知管理员',
        'weeding': weeding.to_dict()
    }), 201

@books.route('/weeding/<int:id>/approve', methods=['POST'])
@jwt_required()
def approve_weeding(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    weeding = BookWeeding.query.get_or_404(id)
    
    if weeding.status != 'pending':
        return jsonify({'error': '该剔旧申请已处理'}), 400
    
    weeding.status = 'approved'
    weeding.approved_by = current_user['id']
    weeding.weeding_date = datetime.utcnow()
    
    book = Book.query.get(weeding.book_id)
    if book:
        book.status = 'weeded'
    
    db.session.commit()
    
    return jsonify({
        'message': '剔旧审批通过',
        'weeding': weeding.to_dict()
    }), 200

@books.route('/weeding', methods=['GET'])
@jwt_required()
def get_weeding_requests():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = BookWeeding.query
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BookWeeding.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'weeding_requests': [w.to_dict() for w in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

# MARC数据导入导出
@books.route('/books/<int:id>/marc', methods=['GET'])
@jwt_required()
def get_book_marc(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    book = Book.query.get_or_404(id)
    
    return jsonify({
        'book_id': book.id,
        'title': book.title,
        'marc_data': book.marc_data
    }), 200

@books.route('/books/<int:id>/marc', methods=['PUT'])
@jwt_required()
def update_book_marc(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    book = Book.query.get_or_404(id)
    data = request.get_json()
    
    if not data or 'marc_data' not in data:
        return jsonify({'error': '缺少MARC数据'}), 400
    
    book.marc_data = data['marc_data']
    db.session.commit()
    
    return jsonify({
        'message': 'MARC数据更新成功',
        'book': book.to_dict()
    }), 200

# 批量导入MARC数据
@books.route('/books/import-marc', methods=['POST'])
@jwt_required()
def import_marc():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'records' not in data:
        return jsonify({'error': '缺少MARC记录数据'}), 400
    
    records = data['records']
    if not isinstance(records, list):
        return jsonify({'error': 'records必须是数组格式'}), 400
    
    imported_count = 0
    failed_count = 0
    errors = []
    
    for record in records:
        try:
            isbn = record.get('isbn', '')
            
            if isbn:
                existing = Book.query.filter_by(isbn=isbn).first()
                if existing:
                    failed_count += 1
                    errors.append(f"ISBN {isbn} 已存在")
                    continue
            
            book = Book(
                title=record.get('title', '未知书名'),
                author=record.get('author'),
                isbn=isbn,
                publisher=record.get('publisher'),
                category=record.get('category'),
                sub_category=record.get('sub_category'),
                call_number=record.get('call_number'),
                copy_number=record.get('copy_number', 1),
                available_copies=record.get('available_copies', 1),
                price=record.get('price'),
                description=record.get('description'),
                marc_data=record.get('marc_data')
            )
            
            db.session.add(book)
            imported_count += 1
            
        except Exception as e:
            failed_count += 1
            errors.append(f"导入失败: {str(e)}")
    
    db.session.commit()
    
    return jsonify({
        'message': f'导入完成',
        'imported_count': imported_count,
        'failed_count': failed_count,
        'errors': errors[:10]
    }), 200
