from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import DigitalAchievement, User, Book
from datetime import datetime
from difflib import SequenceMatcher
from flask import current_app

digital_achievement = Blueprint('digital_achievement', __name__)

def calculate_plagiarism_score(content, existing_achievements):
    if not existing_achievements or len(existing_achievements) == 0:
        return 0.0
    
    max_score = 0.0
    for achievement in existing_achievements:
        if achievement.content:
            score = SequenceMatcher(None, content, achievement.content).ratio()
            max_score = max(max_score, score)
    
    return max_score

# 数字成果提交
@digital_achievement.route('/achievements', methods=['POST'])
@jwt_required()
def create_achievement():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    required_fields = ['title', 'content', 'achievement_type']
    if not data or not all(field in data for field in required_fields):
        return jsonify({'error': '缺少必要字段'}), 400
    
    if data['achievement_type'] not in ['review', 'note', 'report']:
        return jsonify({'error': '无效的成果类型'}), 400
    
    word_count = len(data['content'])
    
    existing_achievements = DigitalAchievement.query.filter(
        DigitalAchievement.achievement_type == data['achievement_type'],
        DigitalAchievement.status != 'rejected'
    ).all()
    
    plagiarism_score = calculate_plagiarism_score(data['content'], existing_achievements)
    
    achievement = DigitalAchievement(
        user_id=current_user['id'],
        book_id=data.get('book_id'),
        title=data['title'],
        content=data['content'],
        achievement_type=data['achievement_type'],
        word_count=word_count,
        plagiarism_score=plagiarism_score,
        status='pending'
    )
    
    db.session.add(achievement)
    db.session.commit()
    
    response_data = {
        'message': '成果提交成功',
        'achievement': achievement.to_dict()
    }
    
    if plagiarism_score >= current_app.config['PLAGIARISM_THRESHOLD']:
        response_data['warning'] = f'检测到较高的重复率 ({plagiarism_score:.1%})，可能需要审核人员关注'
    
    return jsonify(response_data), 201

# 获取我的成果
@digital_achievement.route('/achievements/me', methods=['GET'])
@jwt_required()
def get_my_achievements():
    current_user = get_jwt_identity()
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    achievement_type = request.args.get('achievement_type')
    
    query = DigitalAchievement.query.filter_by(user_id=current_user['id'])
    if status:
        query = query.filter_by(status=status)
    if achievement_type:
        query = query.filter_by(achievement_type=achievement_type)
    
    pagination = query.order_by(DigitalAchievement.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'achievements': [a.to_dict() for a in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

# 获取所有成果（审核人员）
@digital_achievement.route('/achievements', methods=['GET'])
@jwt_required()
def get_all_achievements():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin', '采编']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    achievement_type = request.args.get('achievement_type')
    user_id = request.args.get('user_id', type=int)
    plagiarism_check = request.args.get('plagiarism_check')
    
    query = DigitalAchievement.query
    if status:
        query = query.filter_by(status=status)
    if achievement_type:
        query = query.filter_by(achievement_type=achievement_type)
    if user_id:
        query = query.filter_by(user_id=user_id)
    if plagiarism_check is not None:
        threshold = current_app.config['PLAGIARISM_THRESHOLD']
        if plagiarism_check.lower() == 'true':
            query = query.filter(DigitalAchievement.plagiarism_score >= threshold)
        else:
            query = query.filter(DigitalAchievement.plagiarism_score < threshold)
    
    pagination = query.order_by(DigitalAchievement.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'achievements': [a.to_dict() for a in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

# 获取单个成果详情
@digital_achievement.route('/achievements/<int:id>', methods=['GET'])
@jwt_required()
def get_achievement(id):
    current_user = get_jwt_identity()
    achievement = DigitalAchievement.query.get_or_404(id)
    
    if current_user['user_type'] not in ['librarian', 'admin', '采编'] and achievement.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    return jsonify(achievement.to_dict()), 200

# 审核成果
@digital_achievement.route('/achievements/<int:id>/review', methods=['POST'])
@jwt_required()
def review_achievement(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['librarian', 'admin', '采编']:
        return jsonify({'error': '权限不足'}), 403
    
    achievement = DigitalAchievement.query.get_or_404(id)
    
    if achievement.status != 'pending':
        return jsonify({'error': '该成果已审核'}), 400
    
    data = request.get_json()
    if not data or 'status' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    if data['status'] not in ['approved', 'rejected']:
        return jsonify({'error': '无效的审核状态'}), 400
    
    achievement.status = data['status']
    achievement.reviewed_by = current_user['id']
    achievement.review_comment = data.get('review_comment')
    
    db.session.commit()
    
    return jsonify({
        'message': '审核完成',
        'achievement': achievement.to_dict()
    }), 200

# 修改我的成果
@digital_achievement.route('/achievements/<int:id>', methods=['PUT'])
@jwt_required()
def update_achievement(id):
    current_user = get_jwt_identity()
    achievement = DigitalAchievement.query.get_or_404(id)
    
    if achievement.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    if achievement.status != 'pending':
        return jsonify({'error': '只能修改待审核的成果'}), 400
    
    data = request.get_json()
    
    if 'title' in data:
        achievement.title = data['title']
    if 'content' in data:
        achievement.content = data['content']
        achievement.word_count = len(data['content'])
        
        existing_achievements = DigitalAchievement.query.filter(
            DigitalAchievement.id != id,
            DigitalAchievement.achievement_type == achievement.achievement_type,
            DigitalAchievement.status != 'rejected'
        ).all()
        
        achievement.plagiarism_score = calculate_plagiarism_score(
            data['content'], 
            existing_achievements
        )
    if 'achievement_type' in data and data['achievement_type'] in ['review', 'note', 'report']:
        achievement.achievement_type = data['achievement_type']
    if 'book_id' in data:
        achievement.book_id = data['book_id']
    
    db.session.commit()
    
    response_data = {
        'message': '成果更新成功',
        'achievement': achievement.to_dict()
    }
    
    if achievement.plagiarism_score >= current_app.config['PLAGIARISM_THRESHOLD']:
        response_data['warning'] = f'检测到较高的重复率 ({achievement.plagiarism_score:.1%})，可能需要审核人员关注'
    
    return jsonify(response_data), 200

# 删除我的成果
@digital_achievement.route('/achievements/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_achievement(id):
    current_user = get_jwt_identity()
    achievement = DigitalAchievement.query.get_or_404(id)
    
    if achievement.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    if achievement.status == 'approved':
        return jsonify({'error': '已入库的成果无法删除'}), 400
    
    db.session.delete(achievement)
    db.session.commit()
    
    return jsonify({'message': '成果已删除'}), 200

# 查重检测
@digital_achievement.route('/achievements/check-plagiarism', methods=['POST'])
@jwt_required()
def check_plagiarism():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    if not data or 'content' not in data:
        return jsonify({'error': '缺少内容'}), 400
    
    achievement_type = data.get('achievement_type', 'note')
    
    existing_achievements = DigitalAchievement.query.filter(
        DigitalAchievement.achievement_type == achievement_type,
        DigitalAchievement.status != 'rejected'
    ).all()
    
    plagiarism_score = calculate_plagiarism_score(data['content'], existing_achievements)
    
    similar_achievements = []
    for achievement in existing_achievements:
        if achievement.content:
            score = SequenceMatcher(None, data['content'], achievement.content).ratio()
            if score >= 0.5:
                similar_achievements.append({
                    'id': achievement.id,
                    'title': achievement.title,
                    'author': achievement.user.real_name if achievement.user else None,
                    'similarity': round(score * 100, 1)
                })
    
    similar_achievements.sort(key=lambda x: x['similarity'], reverse=True)
    
    return jsonify({
        'plagiarism_score': plagiarism_score,
        'is_high_risk': plagiarism_score >= current_app.config['PLAGIARISM_THRESHOLD'],
        'threshold': current_app.config['PLAGIARISM_THRESHOLD'],
        'similar_achievements': similar_achievements[:10]
    }), 200

# 成果统计
@digital_achievement.route('/achievements/stats', methods=['GET'])
@jwt_required()
def get_achievement_stats():
    current_user = get_jwt_identity()
    
    if current_user['user_type'] in ['librarian', 'admin', '采编']:
        query = DigitalAchievement.query
        user_filter = 'all'
    else:
        query = DigitalAchievement.query.filter_by(user_id=current_user['id'])
        user_filter = 'mine'
    
    total_count = query.count()
    pending_count = query.filter_by(status='pending').count()
    approved_count = query.filter_by(status='approved').count()
    rejected_count = query.filter_by(status='rejected').count()
    
    type_stats = {
        'review': query.filter_by(achievement_type='review').count(),
        'note': query.filter_by(achievement_type='note').count(),
        'report': query.filter_by(achievement_type='report').count()
    }
    
    high_plagiarism_count = query.filter(
        DigitalAchievement.plagiarism_score >= current_app.config['PLAGIARISM_THRESHOLD']
    ).count()
    
    return jsonify({
        'user_filter': user_filter,
        'total_count': total_count,
        'status_stats': {
            'pending': pending_count,
            'approved': approved_count,
            'rejected': rejected_count
        },
        'type_stats': type_stats,
        'high_plagiarism_count': high_plagiarism_count
    }), 200
