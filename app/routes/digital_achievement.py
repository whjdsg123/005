from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import DigitalAchievement, User, Book
from datetime import datetime
from flask import current_app
from app.services.plagiarism_service import plagiarism_service
from app.services.notification_service import notification_service

digital_achievement = Blueprint('digital_achievement', __name__)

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
    
    plagiarism_result = plagiarism_service.check_against_database(
        new_content=data['content'],
        achievement_type=data['achievement_type']
    )
    
    plagiarism_score = plagiarism_result['max_similarity']
    similar_achievements = plagiarism_result['similar_achievements']
    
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
    db.session.flush()
    
    notification_service.send_digital_achievement_notice(achievement, action='submitted')
    notification_service.create_review_todo_for_editors(achievement=achievement)
    
    db.session.commit()
    
    response_data = {
        'message': '成果提交成功',
        'achievement': achievement.to_dict(),
        'plagiarism_score': plagiarism_score,
        'is_high_risk': plagiarism_result['is_high_risk'],
        'similar_achievements': similar_achievements[:5] if similar_achievements else []
    }
    
    if plagiarism_result['is_high_risk']:
        response_data['warning'] = f'检测到较高的重复率 ({plagiarism_score:.1%})，已标记审核人员重点关注'
    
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
    
    result = achievement.to_dict()
    
    if achievement.content and (current_user['user_type'] in ['librarian', 'admin', '采编']):
        similar_analysis = plagiarism_service.check_against_database(
            new_content=achievement.content,
            achievement_type=achievement.achievement_type,
            exclude_id=achievement.id
        )
        result['similar_analysis'] = similar_analysis
    
    return jsonify(result), 200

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
    
    notification_service.send_digital_achievement_notice(
        achievement, 
        action='approved' if data['status'] == 'approved' else 'rejected'
    )
    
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
        
        plagiarism_result = plagiarism_service.check_against_database(
            new_content=data['content'],
            achievement_type=achievement.achievement_type,
            exclude_id=achievement.id
        )
        
        achievement.plagiarism_score = plagiarism_result['max_similarity']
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
        response_data['warning'] = f'检测到较高的重复率 ({achievement.plagiarism_score:.1%})，已标记审核人员重点关注'
    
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
    
    plagiarism_result = plagiarism_service.check_against_database(
        new_content=data['content'],
        achievement_type=achievement_type
    )
    
    similar_achievements = []
    for sa in plagiarism_result['similar_achievements']:
        similar_achievements.append({
            'id': sa['id'],
            'title': sa['title'],
            'author': sa['user_name'],
            'similarity': round(sa['similarity'] * 100, 1),
            'similarity_details': sa.get('similarity_details', {})
        })
    
    return jsonify({
        'plagiarism_score': plagiarism_result['max_similarity'],
        'is_high_risk': plagiarism_result['is_high_risk'],
        'threshold': current_app.config['PLAGIARISM_THRESHOLD'],
        'similar_achievements': similar_achievements[:10]
    }), 200

# 相似度详情分析
@digital_achievement.route('/achievements/<int:id>/similarity-detail', methods=['GET'])
@jwt_required()
def get_similarity_detail(id):
    current_user = get_jwt_identity()
    achievement = DigitalAchievement.query.get_or_404(id)
    
    if current_user['user_type'] not in ['librarian', 'admin', '采编']:
        return jsonify({'error': '权限不足'}), 403
    
    compare_with_id = request.args.get('compare_with', type=int)
    
    if not compare_with_id:
        return jsonify({'error': '请指定要对比的成果ID'}), 400
    
    compare_achievement = DigitalAchievement.query.get(compare_with_id)
    if not compare_achievement:
        return jsonify({'error': '对比的成果不存在'}), 404
    
    similarity = plagiarism_service.combined_similarity(
        achievement.content,
        compare_achievement.content
    )
    
    similar_segments = plagiarism_service.highlight_similar_segments(
        achievement.content,
        compare_achievement.content,
        threshold=0.6
    )
    
    return jsonify({
        'original_achievement': {
            'id': achievement.id,
            'title': achievement.title,
            'user_name': achievement.user.real_name if achievement.user else None
        },
        'compare_achievement': {
            'id': compare_achievement.id,
            'title': compare_achievement.title,
            'user_name': compare_achievement.user.real_name if compare_achievement.user else None
        },
        'similarity_score': similarity['total_score'],
        'similarity_breakdown': similarity,
        'similar_segments': similar_segments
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
