from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import Budget, BookCategory, PurchaseOrder
from app.forms import BudgetForm
from config import Config

budget = Blueprint('budget', __name__)

def librarian_required(f):
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_librarian():
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

@budget.route('/')
@librarian_required
def index():
    page = request.args.get('page', 1, type=int)
    fiscal_year = request.args.get('year', datetime.now().year, type=int)
    
    query = Budget.query.filter_by(fiscal_year=fiscal_year)
    pagination = query.order_by(Budget.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    total_budget = sum(b.total_amount for b in query.all())
    total_used = sum(b.used_amount for b in query.all())
    total_frozen = sum(b.frozen_amount for b in query.all())
    total_available = total_budget - total_used - total_frozen
    
    years = db.session.query(Budget.fiscal_year).distinct().order_by(Budget.fiscal_year.desc()).all()
    years = [y[0] for y in years]
    if fiscal_year not in years:
        years.append(fiscal_year)
        years.sort(reverse=True)
    
    return render_template('budget/index.html',
                          pagination=pagination,
                          fiscal_year=fiscal_year,
                          years=years,
                          total_budget=total_budget,
                          total_used=total_used,
                          total_frozen=total_frozen,
                          total_available=total_available)

@budget.route('/add', methods=['GET', 'POST'])
@librarian_required
def add():
    form = BudgetForm()
    if form.validate_on_submit():
        category_id = form.category_id.data if form.category_id.data > 0 else None
        
        existing = Budget.query.filter_by(
            fiscal_year=form.fiscal_year.data,
            category_id=category_id
        ).first()
        
        if existing:
            flash('该年度的该分类预算已存在。', 'danger')
            return redirect(url_for('budget.add'))
        
        budget_record = Budget(
            name=form.name.data,
            fiscal_year=form.fiscal_year.data,
            category_id=category_id,
            total_amount=form.total_amount.data
        )
        db.session.add(budget_record)
        db.session.commit()
        
        flash('预算添加成功！', 'success')
        return redirect(url_for('budget.index'))
    
    return render_template('budget/form.html', form=form, title='添加预算')

@budget.route('/<int:budget_id>/edit', methods=['GET', 'POST'])
@librarian_required
def edit(budget_id):
    budget_record = Budget.query.get_or_404(budget_id)
    form = BudgetForm(obj=budget_record)
    
    if form.validate_on_submit():
        if form.total_amount.data < (budget_record.used_amount + budget_record.frozen_amount):
            flash('预算总额不能小于已使用和已冻结的金额。', 'danger')
            return redirect(url_for('budget.edit', budget_id=budget_id))
        
        form.populate_obj(budget_record)
        budget_record.category_id = form.category_id.data if form.category_id.data > 0 else None
        db.session.commit()
        
        flash('预算信息更新成功！', 'success')
        return redirect(url_for('budget.index'))
    
    return render_template('budget/form.html', form=form, title='编辑预算')

@budget.route('/<int:budget_id>')
@librarian_required
def detail(budget_id):
    budget_record = Budget.query.get_or_404(budget_id)
    
    orders = PurchaseOrder.query.filter_by(
        budget_id=budget_id
    ).order_by(PurchaseOrder.created_at.desc()).all()
    
    used_orders = [o for o in orders if o.status in ['approved', 'received']]
    frozen_orders = [o for o in orders if o.status == 'pending']
    
    return render_template('budget/detail.html',
                          budget=budget_record,
                          orders=orders,
                          used_orders=used_orders,
                          frozen_orders=frozen_orders)

@budget.route('/check-availability', methods=['POST'])
@librarian_required
def check_availability():
    budget_id = request.form.get('budget_id', type=int)
    amount = request.form.get('amount', type=float)
    
    budget_record = Budget.query.get_or_404(budget_id)
    
    can_afford = budget_record.can_afford(amount)
    available = budget_record.get_available_amount()
    
    return {
        'can_afford': can_afford,
        'available_amount': float(available),
        'total_amount': float(budget_record.total_amount),
        'used_amount': float(budget_record.used_amount),
        'frozen_amount': float(budget_record.frozen_amount)
    }

@budget.route('/statistics')
@librarian_required
def statistics():
    fiscal_year = request.args.get('year', datetime.now().year, type=int)
    
    budgets = Budget.query.filter_by(fiscal_year=fiscal_year).all()
    
    categories_with_budget = []
    for b in budgets:
        category = BookCategory.query.get(b.category_id) if b.category_id else None
        categories_with_budget.append({
            'budget': b,
            'category': category
        })
    
    overall_stats = {
        'total_budget': sum(b.total_amount for b in budgets),
        'total_used': sum(b.used_amount for b in budgets),
        'total_frozen': sum(b.frozen_amount for b in budgets),
    }
    overall_stats['total_available'] = (
        overall_stats['total_budget'] - 
        overall_stats['total_used'] - 
        overall_stats['total_frozen']
    )
    if overall_stats['total_budget'] > 0:
        overall_stats['usage_rate'] = (
            (overall_stats['total_used'] + overall_stats['total_frozen']) / 
            overall_stats['total_budget'] * 100
        )
    else:
        overall_stats['usage_rate'] = 0
    
    years = db.session.query(Budget.fiscal_year).distinct().order_by(Budget.fiscal_year.desc()).all()
    years = [y[0] for y in years]
    
    return render_template('budget/statistics.html',
                          categories_with_budget=categories_with_budget,
                          overall_stats=overall_stats,
                          fiscal_year=fiscal_year,
                          years=years)
