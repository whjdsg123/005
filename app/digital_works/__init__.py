from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import DigitalWork, Book
from app.forms import DigitalWorkForm
from config import Config

digital_works = Blueprint('digital_works', __name__)

def librarian_required(f):
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_librarian():
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

def check_plagiarism(content):
    """
    简单的查重功能
    在实际系统中，这应该连接到专业的查重服务
    """
    existing_works = DigitalWork.query.filter(
        DigitalWork.status == 'approved'
    ).all()
    
    max_similarity = 0.0
    similar_work = None
    
    content_words = set(content.lower().split())
    
    for work in existing_works:
        work_words = set(work.content.lower().split())
        if not content_words or not work_words:
            continue
        
        intersection = content_words & work_words
        union = content_words | work_words
        similarity = len(intersection) / len(union)
        
        if similarity > max_similarity:
            max_similarity = similarity
            similar_work = work
    
    return max_similarity, similar_work

@digital_works.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    work_type = request.args.get('type', 'all', type=str)
    
    query = DigitalWork.query
    if work_type != 'all':
        query = query.filter_by(work_type=work_type)
    
    if not current_user.is_librarian():
        query = query.filter(
            (DigitalWork.user_id == current_user.id) | 
            (DigitalWork.status == 'approved')
        )
    
    pagination = query.order_by(DigitalWork.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('digital_works/index.html',
                          pagination=pagination,
                          work_type=work_type)

@digital_works.route('/my')
@login_required
def my_works():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = DigitalWork.query.filter_by(user_id=current_user.id)
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(DigitalWork.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('digital_works/my_works.html',
                          pagination=pagination,
                          status=status)

@digital_works.route('/submit', methods=['GET', 'POST'])
@login_required
def submit():
    form = DigitalWorkForm()
    if form.validate_on_submit():
        plagiarism_score, similar_work = check_plagiarism(form.content.data)
        
        work = DigitalWork(
            user_id=current_user.id,
            work_type=form.work_type.data,
            title=form.title.data,
            content=form.content.data,
            book_isbn=form.book_isbn.data,
            book_title=form.book_title.data,
            plagiarism_score=plagiarism_score,
            status='pending'
        )
        
        if similar_work:
            work.plagiarism_details = f'检测到与作品 "{similar_work.title}" (ID: {similar_work.id}) 相似度较高，相似度: {plagiarism_score:.2%}'
        
        db.session.add(work)
        db.session.commit()
        
        if plagiarism_score > 0.5:
            flash(f'您的作品已提交，但检测到较高的重复率 ({plagiarism_score:.2%})，请等待审核。', 'warning')
        else:
            flash('您的作品已提交，等待审核。', 'success')
        
        return redirect(url_for('digital_works.my_works'))
    
    book_isbn = request.args.get('book_isbn', '')
    book_title = request.args.get('book_title', '')
    if book_isbn:
        form.book_isbn.data = book_isbn
    if book_title:
        form.book_title.data = book_title
    
    return render_template('digital_works/form.html', form=form, title='提交数字成果')

@digital_works.route('/<int:work_id>')
@login_required
def detail(work_id):
    work = DigitalWork.query.get_or_404(work_id)
    
    if not current_user.is_librarian() and work.user_id != current_user.id and work.status != 'approved':
        abort(403)
    
    related_book = None
    if work.book_isbn:
        related_book = Book.query.filter_by(isbn=work.book_isbn).first()
    
    return render_template('digital_works/detail.html',
                          work=work,
                          related_book=related_book)

@digital_works.route('/pending')
@librarian_required
def pending():
    page = request.args.get('page', 1, type=int)
    pagination = DigitalWork.query.filter_by(
        status='pending'
    ).order_by(DigitalWork.created_at).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('digital_works/pending.html', pagination=pagination)

@digital_works.route('/<int:work_id>/review', methods=['GET', 'POST'])
@librarian_required
def review(work_id):
    work = DigitalWork.query.get_or_404(work_id)
    
    if work.status != 'pending':
        flash('该作品已审核。', 'danger')
        return redirect(url_for('digital_works.pending'))
    
    if request.method == 'POST':
        action = request.form.get('action')
        comment = request.form.get('comment', '')
        
        if action == 'approve':
            work.status = 'approved'
        elif action == 'reject':
            work.status = 'rejected'
        
        work.reviewer_id = current_user.id
        work.review_comment = comment
        work.reviewed_at = datetime.utcnow()
        db.session.commit()
        
        flash(f'作品已{action == "approve" and "通过" or "拒绝"}。', 'success')
        return redirect(url_for('digital_works.pending'))
    
    return render_template('digital_works/review.html', work=work)

@digital_works.route('/approved')
@login_required
def approved():
    page = request.args.get('page', 1, type=int)
    work_type = request.args.get('type', 'all', type=str)
    
    query = DigitalWork.query.filter_by(status='approved')
    if work_type != 'all':
        query = query.filter_by(work_type=work_type)
    
    pagination = query.order_by(DigitalWork.reviewed_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('digital_works/approved.html',
                          pagination=pagination,
                          work_type=work_type)

@digital_works.route('/<int:work_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(work_id):
    work = DigitalWork.query.get_or_404(work_id)
    
    if work.user_id != current_user.id:
        abort(403)
    
    if work.status != 'pending':
        flash('只能编辑待审核的作品。', 'danger')
        return redirect(url_for('digital_works.my_works'))
    
    form = DigitalWorkForm(obj=work)
    if form.validate_on_submit():
        form.populate_obj(work)
        
        plagiarism_score, similar_work = check_plagiarism(form.content.data)
        work.plagiarism_score = plagiarism_score
        
        if similar_work:
            work.plagiarism_details = f'检测到与作品 "{similar_work.title}" (ID: {similar_work.id}) 相似度较高，相似度: {plagiarism_score:.2%}'
        else:
            work.plagiarism_details = None
        
        db.session.commit()
        
        flash('作品已更新。', 'success')
        return redirect(url_for('digital_works.detail', work_id=work.id))
    
    return render_template('digital_works/form.html', form=form, title='编辑作品')

@digital_works.route('/<int:work_id>/delete', methods=['POST'])
@login_required
def delete(work_id):
    work = DigitalWork.query.get_or_404(work_id)
    
    if work.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if work.status == 'approved' and not current_user.is_librarian():
        flash('已通过的作品无法删除。', 'danger')
        return redirect(url_for('digital_works.my_works'))
    
    db.session.delete(work)
    db.session.commit()
    
    flash('作品已删除。', 'success')
    return redirect(url_for('digital_works.my_works'))
