from datetime import datetime, timedelta
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import Book, BookCategory, BookRecommendation, PurchaseOrder, BorrowRecord, BookReservation, BookDiscard, MARCData
from app.forms import BookForm, BookRecommendationForm, PurchaseOrderForm, BookCategoryForm
from config import Config

books = Blueprint('books', __name__)

def librarian_required(f):
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_librarian():
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

@books.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    category_id = request.args.get('category', 0, type=int)
    search = request.args.get('search', '', type=str)
    
    query = Book.query
    if category_id > 0:
        query = query.filter_by(category_id=category_id)
    if search:
        query = query.filter(
            (Book.title.contains(search)) |
            (Book.author.contains(search)) |
            (Book.isbn.contains(search))
        )
    
    pagination = query.order_by(Book.title).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    categories = BookCategory.query.order_by(BookCategory.code).all()
    
    return render_template('books/index.html',
                          pagination=pagination,
                          categories=categories,
                          search=search,
                          selected_category=category_id)

@books.route('/<int:book_id>')
@login_required
def detail(book_id):
    book = Book.query.get_or_404(book_id)
    marc_data = MARCData.query.filter_by(book_id=book_id).first()
    recent_borrows = BorrowRecord.query.filter_by(
        book_id=book_id
    ).order_by(BorrowRecord.borrow_date.desc()).limit(10).all()
    
    return render_template('books/detail.html',
                          book=book,
                          marc_data=marc_data,
                          recent_borrows=recent_borrows)

@books.route('/add', methods=['GET', 'POST'])
@librarian_required
def add():
    form = BookForm()
    if form.validate_on_submit():
        if Book.query.filter_by(isbn=form.isbn.data).first():
            flash('该ISBN的图书已存在。', 'danger')
            return redirect(url_for('books.add'))
        
        book = Book(
            isbn=form.isbn.data,
            title=form.title.data,
            author=form.author.data,
            publisher=form.publisher.data,
            publish_date=form.publish_date.data,
            category_id=form.category_id.data,
            price=form.price.data,
            pages=form.pages.data,
            description=form.description.data,
            total_copies=form.total_copies.data,
            available_copies=form.total_copies.data,
            status=form.status.data
        )
        db.session.add(book)
        db.session.commit()
        
        flash('图书添加成功！', 'success')
        return redirect(url_for('books.detail', book_id=book.id))
    
    return render_template('books/form.html', form=form, title='添加图书')

@books.route('/<int:book_id>/edit', methods=['GET', 'POST'])
@librarian_required
def edit(book_id):
    book = Book.query.get_or_404(book_id)
    form = BookForm(obj=book)
    
    if form.validate_on_submit():
        if form.isbn.data != book.isbn and Book.query.filter_by(isbn=form.isbn.data).first():
            flash('该ISBN已被其他图书使用。', 'danger')
            return redirect(url_for('books.edit', book_id=book_id))
        
        form.populate_obj(book)
        if book.available_copies > book.total_copies:
            book.available_copies = book.total_copies
        db.session.commit()
        
        flash('图书信息更新成功！', 'success')
        return redirect(url_for('books.detail', book_id=book.id))
    
    return render_template('books/form.html', form=form, title='编辑图书')

@books.route('/recommend', methods=['GET', 'POST'])
@login_required
def recommend():
    form = BookRecommendationForm()
    if form.validate_on_submit():
        recommendation = BookRecommendation(
            user_id=current_user.id,
            isbn=form.isbn.data,
            title=form.title.data,
            author=form.author.data,
            publisher=form.publisher.data,
            reason=form.reason.data
        )
        db.session.add(recommendation)
        db.session.commit()
        
        flash('荐购申请已提交，等待审核。', 'success')
        return redirect(url_for('books.my_recommendations'))
    
    return render_template('books/recommend.html', form=form)

@books.route('/my-recommendations')
@login_required
def my_recommendations():
    page = request.args.get('page', 1, type=int)
    pagination = BookRecommendation.query.filter_by(
        user_id=current_user.id
    ).order_by(BookRecommendation.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/my_recommendations.html', pagination=pagination)

@books.route('/recommendations')
@librarian_required
def recommendations():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = BookRecommendation.query
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BookRecommendation.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/recommendations.html',
                          pagination=pagination,
                          status=status)

@books.route('/recommendations/<int:rec_id>/review', methods=['GET', 'POST'])
@librarian_required
def review_recommendation(rec_id):
    recommendation = BookRecommendation.query.get_or_404(rec_id)
    
    if request.method == 'POST':
        action = request.form.get('action')
        comment = request.form.get('comment', '')
        
        if action == 'approve':
            recommendation.status = 'approved'
            recommendation.review_comment = comment
        elif action == 'reject':
            recommendation.status = 'rejected'
            recommendation.review_comment = comment
        
        recommendation.reviewer_id = current_user.id
        recommendation.reviewed_at = datetime.utcnow()
        db.session.commit()
        
        try:
            from app.messages import notify_recommendation_result
            notify_recommendation_result(rec_id)
        except Exception as e:
            print(f"Error sending recommendation notification: {e}")
        
        flash(f'荐购申请已{action == "approve" and "通过" or "拒绝"}，通知已发送。', 'success')
        return redirect(url_for('books.recommendations'))
    
    return render_template('books/review_recommendation.html',
                          recommendation=recommendation)

@books.route('/purchase-orders')
@librarian_required
def purchase_orders():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = PurchaseOrder.query
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(PurchaseOrder.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/purchase_orders.html',
                          pagination=pagination,
                          status=status)

@books.route('/purchase-order/create', methods=['GET', 'POST'])
@librarian_required
def create_purchase_order():
    form = PurchaseOrderForm()
    if form.validate_on_submit():
        from app.models import Budget
        budget = Budget.query.get(form.budget_id.data)
        
        total_amount = form.quantity.data * form.unit_price.data
        if not budget.can_afford(total_amount):
            flash(f'预算不足。当前剩余预算：{budget.get_available_amount()}', 'danger')
            return redirect(url_for('books.create_purchase_order'))
        
        budget.freeze(total_amount)
        
        order = PurchaseOrder(
            order_number=f'PO{datetime.now().strftime("%Y%m%d%H%M%S")}',
            isbn=form.isbn.data,
            title=form.title.data,
            author=form.author.data,
            publisher=form.publisher.data,
            category_id=form.category_id.data,
            quantity=form.quantity.data,
            unit_price=form.unit_price.data,
            total_amount=total_amount,
            budget_id=form.budget_id.data,
            supplier=form.supplier.data,
            created_by=current_user.id
        )
        db.session.add(order)
        db.session.commit()
        
        flash('采购订单已创建，预算已冻结。', 'success')
        return redirect(url_for('books.purchase_orders'))
    
    return render_template('books/purchase_order_form.html',
                          form=form,
                          title='创建采购订单')

@books.route('/purchase-order/<int:order_id>/approve', methods=['POST'])
@librarian_required
def approve_purchase_order(order_id):
    order = PurchaseOrder.query.get_or_404(order_id)
    
    if order.status != 'pending':
        flash('只有待审批的订单可以审批。', 'danger')
        return redirect(url_for('books.purchase_orders'))
    
    order.status = 'approved'
    order.approved_by = current_user.id
    order.approved_at = datetime.utcnow()
    db.session.commit()
    
    flash('采购订单已批准。', 'success')
    return redirect(url_for('books.purchase_orders'))

@books.route('/purchase-order/<int:order_id>/receive', methods=['POST'])
@librarian_required
def receive_purchase_order(order_id):
    order = PurchaseOrder.query.get_or_404(order_id)
    
    if order.status != 'approved':
        flash('只有已批准的订单可以验收。', 'danger')
        return redirect(url_for('books.purchase_orders'))
    
    from app.models import Budget
    budget = Budget.query.get(order.budget_id)
    budget.use(order.total_amount)
    
    existing_book = Book.query.filter_by(isbn=order.isbn).first()
    if existing_book:
        existing_book.total_copies += order.quantity
        existing_book.available_copies += order.quantity
    else:
        book = Book(
            isbn=order.isbn,
            title=order.title,
            author=order.author or '',
            publisher=order.publisher,
            category_id=order.category_id,
            price=order.unit_price,
            total_copies=order.quantity,
            available_copies=order.quantity
        )
        db.session.add(book)
    
    order.status = 'received'
    order.received_at = datetime.utcnow()
    db.session.commit()
    
    book_for_notify = existing_book if existing_book else book
    if book_for_notify:
        pending_reservations = BookReservation.query.filter_by(
            book_id=book_for_notify.id,
            status='pending'
        ).all()
        
        notified_count = 0
        for reservation in pending_reservations:
            try:
                from app.messages import notify_book_available
                notify_book_available(reservation.id)
                reservation.status = 'available'
                reservation.notified_at = datetime.utcnow()
                notified_count += 1
            except Exception as e:
                print(f"Error sending book available notification: {e}")
        
        db.session.commit()
        
        if notified_count > 0:
            flash(f'图书已验收并入库。已通知 {notified_count} 位预约读者。', 'success')
        else:
            flash('图书已验收并入库。', 'success')
    else:
        flash('图书已验收并入库。', 'success')
    
    return redirect(url_for('books.purchase_orders'))

@books.route('/<int:book_id>/borrow', methods=['POST'])
@login_required
def borrow(book_id):
    book = Book.query.get_or_404(book_id)
    
    if book.available_copies <= 0:
        flash('该书暂无库存。', 'danger')
        return redirect(url_for('books.detail', book_id=book_id))
    
    active_borrows = BorrowRecord.query.filter_by(
        user_id=current_user.id,
        status='borrowed'
    ).count()
    
    if active_borrows >= 5:
        flash('您的借阅数量已达上限。', 'danger')
        return redirect(url_for('books.detail', book_id=book_id))
    
    due_date = datetime.utcnow() + timedelta(days=Config.BORROW_DAYS)
    
    borrow_record = BorrowRecord(
        user_id=current_user.id,
        book_id=book_id,
        due_date=due_date
    )
    
    book.available_copies -= 1
    db.session.add(borrow_record)
    db.session.commit()
    
    flash(f'借阅成功！请于 {due_date.strftime("%Y-%m-%d")} 前归还。', 'success')
    return redirect(url_for('books.my_borrows'))

@books.route('/my-borrows')
@login_required
def my_borrows():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = BorrowRecord.query.filter_by(user_id=current_user.id)
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BorrowRecord.borrow_date.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/my_borrows.html',
                          pagination=pagination,
                          status=status)

@books.route('/borrow-records')
@librarian_required
def borrow_records():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = BorrowRecord.query
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(BorrowRecord.borrow_date.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/borrow_records.html',
                          pagination=pagination,
                          status=status)

@books.route('/borrow/<int:record_id>/return', methods=['POST'])
@librarian_required
def return_book(record_id):
    record = BorrowRecord.query.get_or_404(record_id)
    
    if record.status != 'borrowed':
        flash('该记录不是借阅状态。', 'danger')
        return redirect(url_for('books.borrow_records'))
    
    record.status = 'returned'
    record.return_date = datetime.utcnow()
    
    if record.return_date > record.due_date:
        days_overdue = (record.return_date - record.due_date).days
        fine = days_overdue * 0.5
        record.fine_amount = fine
        flash(f'该书超期 {days_overdue} 天，罚款 {fine} 元。', 'warning')
    
    book = Book.query.get(record.book_id)
    book.available_copies += 1
    db.session.commit()
    
    flash('图书已归还。', 'success')
    return redirect(url_for('books.borrow_records'))

@books.route('/borrow/<int:record_id>/renew', methods=['POST'])
@login_required
def renew_book(record_id):
    record = BorrowRecord.query.get_or_404(record_id)
    
    if record.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if record.status != 'borrowed':
        flash('该记录不是借阅状态。', 'danger')
        return redirect(url_for('books.my_borrows'))
    
    if record.renew_count >= Config.MAX_RENEW_TIMES:
        flash('已达到最大续借次数。', 'danger')
        return redirect(url_for('books.my_borrows'))
    
    record.renew_count += 1
    record.due_date += timedelta(days=Config.RENEW_DAYS)
    db.session.commit()
    
    flash(f'续借成功！新的到期日期：{record.due_date.strftime("%Y-%m-%d")}', 'success')
    return redirect(url_for('books.my_borrows'))

@books.route('/<int:book_id>/reserve', methods=['POST'])
@login_required
def reserve_book(book_id):
    book = Book.query.get_or_404(book_id)
    
    existing_reservation = BookReservation.query.filter_by(
        user_id=current_user.id,
        book_id=book_id,
        status='pending'
    ).first()
    
    if existing_reservation:
        flash('您已预约过该书。', 'danger')
        return redirect(url_for('books.detail', book_id=book_id))
    
    if book.available_copies > 0:
        flash('该书有库存，可直接借阅。', 'info')
        return redirect(url_for('books.detail', book_id=book_id))
    
    reservation = BookReservation(
        user_id=current_user.id,
        book_id=book_id,
        expiry_date=datetime.utcnow() + timedelta(days=7)
    )
    db.session.add(reservation)
    db.session.commit()
    
    flash('预约成功！图书到馆后将通知您。', 'success')
    return redirect(url_for('books.my_reservations'))

@books.route('/my-reservations')
@login_required
def my_reservations():
    page = request.args.get('page', 1, type=int)
    pagination = BookReservation.query.filter_by(
        user_id=current_user.id
    ).order_by(BookReservation.reservation_date.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('books/my_reservations.html', pagination=pagination)

@books.route('/<int:book_id>/discard', methods=['GET', 'POST'])
@librarian_required
def discard_book(book_id):
    book = Book.query.get_or_404(book_id)
    
    if request.method == 'POST':
        reason = request.form.get('reason', '')
        if not reason:
            flash('请填写剔旧原因。', 'danger')
            return redirect(url_for('books.discard_book', book_id=book_id))
        
        discard = BookDiscard(
            book_id=book_id,
            discard_reason=reason,
            processed_by=current_user.id
        )
        db.session.add(discard)
        
        book.status = 'discarded'
        book.available_copies = 0
        db.session.commit()
        
        flash('剔旧申请已提交。', 'success')
        return redirect(url_for('books.discards'))
    
    return render_template('books/discard_form.html', book=book)

@books.route('/discards')
@librarian_required
def discards():
    page = request.args.get('page', 1, type=int)
    pagination = BookDiscard.query.order_by(
        BookDiscard.discard_date.desc()
    ).paginate(page=page, per_page=Config.PER_PAGE, error_out=False)
    
    return render_template('books/discards.html', pagination=pagination)

@books.route('/categories')
@login_required
def categories():
    categories = BookCategory.query.filter_by(parent_id=None).order_by(BookCategory.code).all()
    return render_template('books/categories.html', categories=categories)

@books.route('/categories/add', methods=['GET', 'POST'])
@librarian_required
def add_category():
    form = BookCategoryForm()
    if form.validate_on_submit():
        if BookCategory.query.filter_by(code=form.code.data).first():
            flash('该分类号已存在。', 'danger')
            return redirect(url_for('books.add_category'))
        
        category = BookCategory(
            code=form.code.data,
            name=form.name.data,
            description=form.description.data,
            parent_id=form.parent_id.data if form.parent_id.data > 0 else None
        )
        db.session.add(category)
        db.session.commit()
        
        flash('图书分类添加成功！', 'success')
        return redirect(url_for('books.categories'))
    
    return render_template('books/category_form.html', form=form, title='添加分类')
