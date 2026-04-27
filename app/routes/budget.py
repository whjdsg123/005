from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import Budget, BookAcquisition, BookRecommendation, Book
from datetime import datetime

budget = Blueprint('budget', __name__)

# 预算管理
@budget.route('/budgets', methods=['POST'])
@jwt_required()
def create_budget():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'category' not in data or 'total_amount' not in data or 'fiscal_year' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    if Budget.query.filter_by(category=data['category'], fiscal_year=data['fiscal_year']).first():
        return jsonify({'error': '该类别该年度预算已存在'}), 400
    
    new_budget = Budget(
        category=data['category'],
        total_amount=data['total_amount'],
        fiscal_year=data['fiscal_year'],
        description=data.get('description')
    )
    
    db.session.add(new_budget)
    db.session.commit()
    
    return jsonify({
        'message': '预算创建成功',
        'budget': new_budget.to_dict()
    }), 201

@budget.route('/budgets', methods=['GET'])
@jwt_required()
def get_budgets():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    category = request.args.get('category')
    fiscal_year = request.args.get('fiscal_year')
    is_active = request.args.get('is_active')
    
    query = Budget.query
    if category:
        query = query.filter_by(category=category)
    if fiscal_year:
        query = query.filter_by(fiscal_year=fiscal_year)
    if is_active is not None:
        query = query.filter_by(is_active=is_active.lower() == 'true')
    
    pagination = query.order_by(Budget.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'budgets': [b.to_dict() for b in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@budget.route('/budgets/<int:id>', methods=['GET'])
@jwt_required()
def get_budget(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    budget_item = Budget.query.get_or_404(id)
    return jsonify(budget_item.to_dict()), 200

@budget.route('/budgets/<int:id>', methods=['PUT'])
@jwt_required()
def update_budget(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    budget_item = Budget.query.get_or_404(id)
    data = request.get_json()
    
    if 'total_amount' in data:
        if data['total_amount'] < (budget_item.used_amount + budget_item.locked_amount):
            return jsonify({'error': '预算总额不能小于已使用和已锁定金额之和'}), 400
        budget_item.total_amount = data['total_amount']
    
    if 'description' in data:
        budget_item.description = data['description']
    if 'is_active' in data:
        budget_item.is_active = data['is_active']
    
    db.session.commit()
    
    return jsonify({
        'message': '预算更新成功',
        'budget': budget_item.to_dict()
    }), 200

@budget.route('/budgets/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_budget(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    budget_item = Budget.query.get_or_404(id)
    
    if budget_item.used_amount > 0 or budget_item.locked_amount > 0:
        return jsonify({'error': '该预算有已使用或已锁定金额，无法删除'}), 400
    
    db.session.delete(budget_item)
    db.session.commit()
    
    return jsonify({'message': '预算删除成功'}), 200

# 图书采访模块
@budget.route('/acquisitions', methods=['POST'])
@jwt_required()
def create_acquisition():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    required_fields = ['title', 'price', 'quantity', 'budget_id']
    if not data or not all(field in data for field in required_fields):
        return jsonify({'error': '缺少必要字段'}), 400
    
    budget_item = Budget.query.get_or_404(data['budget_id'])
    
    if not budget_item.is_active:
        return jsonify({'error': '该预算已禁用'}), 400
    
    total_price = data['price'] * data['quantity']
    remaining = budget_item.total_amount - budget_item.used_amount - budget_item.locked_amount
    
    if total_price > remaining:
        return jsonify({
            'error': f'预算不足，剩余额度: {remaining:.2f}，所需金额: {total_price:.2f}'
        }), 400
    
    category = data.get('category')
    if category and budget_item.category != '综合' and budget_item.category != category:
        return jsonify({
            'error': f'图书类别不匹配，预算类别: {budget_item.category}，图书类别: {category}'
        }), 400
    
    recommendation = None
    if 'recommendation_id' in data and data['recommendation_id']:
        recommendation = BookRecommendation.query.get(data['recommendation_id'])
        if not recommendation:
            return jsonify({'error': '荐购记录不存在'}), 404
        if recommendation.status != 'approved':
            return jsonify({'error': '荐购记录未通过审核'}), 400
    
    acquisition = BookAcquisition(
        recommendation_id=data.get('recommendation_id'),
        title=data['title'],
        author=data.get('author'),
        isbn=data.get('isbn'),
        publisher=data.get('publisher'),
        category=category,
        price=data['price'],
        quantity=data['quantity'],
        total_price=total_price,
        budget_id=data['budget_id'],
        status='pending'
    )
    
    budget_item.locked_amount += total_price
    
    db.session.add(acquisition)
    db.session.commit()
    
    return jsonify({
        'message': '采访订单创建成功，预算已冻结',
        'acquisition': acquisition.to_dict(),
        'remaining_budget': budget_item.total_amount - budget_item.used_amount - budget_item.locked_amount
    }), 201

@budget.route('/acquisitions', methods=['GET'])
@jwt_required()
def get_acquisitions():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    budget_id = request.args.get('budget_id', type=int)
    
    query = BookAcquisition.query
    if status:
        query = query.filter_by(status=status)
    if budget_id:
        query = query.filter_by(budget_id=budget_id)
    
    pagination = query.order_by(BookAcquisition.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'acquisitions': [a.to_dict() for a in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@budget.route('/acquisitions/<int:id>', methods=['GET'])
@jwt_required()
def get_acquisition(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    acquisition = BookAcquisition.query.get_or_404(id)
    return jsonify(acquisition.to_dict()), 200

@budget.route('/acquisitions/<int:id>/approve', methods=['POST'])
@jwt_required()
def approve_acquisition(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    acquisition = BookAcquisition.query.get_or_404(id)
    
    if acquisition.status != 'pending':
        return jsonify({'error': '该订单已处理'}), 400
    
    budget_item = Budget.query.get(acquisition.budget_id)
    
    remaining = budget_item.total_amount - budget_item.used_amount
    if acquisition.total_price > remaining:
        return jsonify({
            'error': f'预算不足，剩余额度: {remaining:.2f}，所需金额: {acquisition.total_price:.2f}'
        }), 400
    
    book = Book(
        title=acquisition.title,
        author=acquisition.author,
        isbn=acquisition.isbn,
        publisher=acquisition.publisher,
        category=acquisition.category,
        price=acquisition.price,
        copy_number=acquisition.quantity,
        available_copies=acquisition.quantity
    )
    
    db.session.add(book)
    db.session.flush()
    
    acquisition.status = 'ordered'
    acquisition.book_id = book.id
    
    budget_item.locked_amount -= acquisition.total_price
    budget_item.used_amount += acquisition.total_price
    
    if acquisition.recommendation_id:
        recommendation = BookRecommendation.query.get(acquisition.recommendation_id)
        if recommendation:
            recommendation.status = 'ordered'
    
    db.session.commit()
    
    return jsonify({
        'message': '订单审批通过，已下订',
        'acquisition': acquisition.to_dict(),
        'book': book.to_dict(),
        'remaining_budget': budget_item.total_amount - budget_item.used_amount - budget_item.locked_amount
    }), 200

@budget.route('/acquisitions/<int:id>/cancel', methods=['POST'])
@jwt_required()
def cancel_acquisition(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    acquisition = BookAcquisition.query.get_or_404(id)
    
    if acquisition.status not in ['pending', 'ordered']:
        return jsonify({'error': '该订单无法取消'}), 400
    
    budget_item = Budget.query.get(acquisition.budget_id)
    
    if acquisition.status == 'pending':
        budget_item.locked_amount -= acquisition.total_price
    elif acquisition.status == 'ordered':
        budget_item.used_amount -= acquisition.total_price
        
        if acquisition.book_id:
            book = Book.query.get(acquisition.book_id)
            if book:
                book.status = 'cancelled'
    
    acquisition.status = 'cancelled'
    
    if acquisition.recommendation_id:
        recommendation = BookRecommendation.query.get(acquisition.recommendation_id)
        if recommendation:
            recommendation.status = 'approved'
    
    db.session.commit()
    
    return jsonify({
        'message': '订单已取消，预算已释放',
        'acquisition': acquisition.to_dict()
    }), 200

@budget.route('/acquisitions/<int:id>/receive', methods=['POST'])
@jwt_required()
def receive_acquisition(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    acquisition = BookAcquisition.query.get_or_404(id)
    
    if acquisition.status != 'ordered':
        return jsonify({'error': '该订单未处于订购状态'}), 400
    
    acquisition.status = 'received'
    
    if acquisition.recommendation_id:
        recommendation = BookRecommendation.query.get(acquisition.recommendation_id)
        if recommendation:
            recommendation.status = 'completed'
    
    db.session.commit()
    
    return jsonify({
        'message': '图书已验收',
        'acquisition': acquisition.to_dict()
    }), 200

# 预算统计
@budget.route('/budgets/stats', methods=['GET'])
@jwt_required()
def get_budget_stats():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    fiscal_year = request.args.get('fiscal_year')
    
    query = Budget.query
    if fiscal_year:
        query = query.filter_by(fiscal_year=fiscal_year)
    
    budgets = query.all()
    
    total_budget = sum(b.total_amount for b in budgets)
    total_used = sum(b.used_amount for b in budgets)
    total_locked = sum(b.locked_amount for b in budgets)
    total_remaining = total_budget - total_used - total_locked
    
    category_stats = []
    for b in budgets:
        remaining = b.total_amount - b.used_amount - b.locked_amount
        usage_rate = (b.used_amount / b.total_amount * 100) if b.total_amount > 0 else 0
        
        category_stats.append({
            'category': b.category,
            'fiscal_year': b.fiscal_year,
            'total_amount': b.total_amount,
            'used_amount': b.used_amount,
            'locked_amount': b.locked_amount,
            'remaining_amount': remaining,
            'usage_rate': round(usage_rate, 2)
        })
    
    return jsonify({
        'total_budget': total_budget,
        'total_used': total_used,
        'total_locked': total_locked,
        'total_remaining': total_remaining,
        'overall_usage_rate': round((total_used / total_budget * 100) if total_budget > 0 else 0, 2),
        'category_stats': category_stats
    }), 200
